# -*- coding: utf-8 -*-
"""
数据导入脚本：原始 CSV → 清洗 → 入库 MySQL
用法：
    python scripts/import_data.py            # 清洗并导入（先清空明细表）
    python scripts/import_data.py --no-clean # 只校验不写库

每一步都有打印，方便答辩时说明处理过程。
"""
import sys
import argparse
from datetime import datetime
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from backend.config import RAW_DIR, REPORT_DIR, ensure_dirs
from backend.utils.db import get_cursor, query_all, query_one

SOURCE_FILE = "大学生毕业就业选择样例数据_10000条.csv"

# 毕业去向 → 是否"已落实"
EMPLOYED_DESTINATIONS = {"就业", "创业", "公务员", "自由职业"}
VALID_EDUCATION = {"本科", "硕士", "博士"}
VALID_GENDER = {"男", "女"}


def load_raw():
    path = RAW_DIR / SOURCE_FILE
    if not path.exists():
        raise FileNotFoundError(f"未找到数据文件：{path}")
    df = pd.read_csv(path, encoding="utf-8-sig")
    print(f"[1/5] 读取原始数据：{path.name}，{len(df)} 行，{len(df.columns)} 列")
    return df


def clean(df):
    """清洗：去重、去空格、类型转换、枚举校验"""
    raw_count = len(df)

    df.columns = [c.strip() for c in df.columns]
    for col in df.columns:
        if pd.api.types.is_string_dtype(df[col]):
            df[col] = df[col].astype(str).str.strip()

    df = df.drop_duplicates(subset=["ID"], keep="first")
    dup_removed = raw_count - len(df)

    df["期望薪资"] = pd.to_numeric(df["期望薪资"], errors="coerce")
    df["满意度评分"] = pd.to_numeric(df["满意度评分"], errors="coerce")
    df["ID"] = pd.to_numeric(df["ID"], errors="coerce")

    # 关键字段缺失 → 丢弃
    before = len(df)
    df = df.dropna(subset=["ID", "专业", "学历", "毕业去向", "期望薪资", "满意度评分"])
    null_dropped = before - len(df)

    # 枚举校验
    before = len(df)
    df = df[df["性别"].isin(VALID_GENDER)]
    df = df[df["学历"].isin(VALID_EDUCATION)]
    enum_dropped = before - len(df)

    # 异常值：薪资范围外的标记剔除
    before = len(df)
    df = df[(df["期望薪资"] > 0) & (df["期望薪资"] <= 100000)]
    df = df[(df["满意度评分"] >= 1) & (df["满意度评分"] <= 5)]
    outlier_dropped = before - len(df)

    print(f"[2/5] 清洗完成：原始 {raw_count} 行 → 有效 {len(df)} 行")
    print(f"      去重 {dup_removed} 行 | 关键字段缺失 {null_dropped} 行 | "
          f"枚举异常 {enum_dropped} 行 | 数值异常 {outlier_dropped} 行")
    return df, {
        "raw": raw_count,
        "dup": dup_removed,
        "null": null_dropped,
        "enum": enum_dropped,
        "outlier": outlier_dropped,
    }


def map_college(df):
    """专业 → 学院：查映射表，缺失的直接报错，不静默丢数据"""
    mapping = {r["major_name"]: r for r in query_all(
        "SELECT m.major_name, m.college_code, c.id AS college_id "
        "FROM dim_major_college m JOIN sys_college c ON m.college_code = c.college_code"
    )}
    missing = sorted(set(df["专业"]) - set(mapping))
    if missing:
        raise ValueError(f"以下专业在映射表中不存在，请先补 dim_major_college：{missing}")

    df = df.copy()
    df["college_id"] = df["专业"].map(lambda m: mapping[m]["college_id"])
    print(f"[3/5] 专业映射学院完成：{len(mapping)} 个专业全部命中")
    return df


def insert_rows(df):
    rows = []
    for r in df.itertuples(index=False):
        rows.append((
            int(r.ID), r.性别, r.专业, int(r.college_id), r.学历, r.毕业去向,
            r.就业行业, int(r.期望薪资), r.工作城市, int(r.满意度评分),
            1 if r.是否有实习经历 == "是" else 0,
            "Y" if r.是否有实习经历 == "是" else "N",
            SOURCE_FILE,
        ))

    sql = ("INSERT INTO dwd_graduate (graduate_id, gender, major, college_id, education, "
           "destination, industry, expect_salary, city, satisfaction, is_employed, "
           "has_internship, source_file) "
           "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)")

    with get_cursor(commit=True) as cur:
        cur.execute("DELETE FROM dwd_graduate")
        cur.executemany(sql, rows)
        inserted = cur.rowcount
    print(f"[4/5] 入库完成：写入 {inserted} 行（原表已清空重建）")
    return inserted


def log_import(total, success, fail, status, error=""):
    with get_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO data_import_log (file_name, data_type, total_rows, success_rows, "
            "fail_rows, status, error_msg, operator_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (SOURCE_FILE, "graduate", total, success, fail, status, error[:1000], None),
        )


def build_report(df, stats, inserted):
    ensure_dirs()
    lines = []
    lines.append("=" * 60)
    lines.append("数据质量报告 · 毕业生就业数据")
    lines.append(f"生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append("=" * 60)
    lines.append(f"原始行数：{stats['raw']}    有效行数：{len(df)}    入库行数：{inserted}")
    lines.append(f"去重：{stats['dup']}  缺失：{stats['null']}  枚举异常：{stats['enum']}  数值异常：{stats['outlier']}")
    lines.append("")
    lines.append("-- 毕业去向分布 --")
    for k, v in df["毕业去向"].value_counts().items():
        lines.append(f"  {k:<8}{v:>6} 人  {v / len(df) * 100:>6.2f}%")
    lines.append("")
    lines.append("-- 学历分布 --")
    for k, v in df["学历"].value_counts().items():
        lines.append(f"  {k:<8}{v:>6} 人")
    lines.append("")
    lines.append("-- 专业分布 --")
    for k, v in df["专业"].value_counts().items():
        lines.append(f"  {k:<12}{v:>6} 人")
    lines.append("")
    lines.append("-- 就业行业分布 --")
    for k, v in df["就业行业"].value_counts().items():
        lines.append(f"  {k:<10}{v:>6} 人")
    lines.append("")
    s = df["期望薪资"]
    lines.append("-- 期望薪资 --")
    lines.append(f"  最小 {s.min():.0f} | 最大 {s.max():.0f} | 均值 {s.mean():.2f} | 中位数 {s.median():.0f}")
    lines.append("")
    lines.append("-- 实习经历 --")
    for k, v in df["是否有实习经历"].value_counts().items():
        lines.append(f"  {k:<4}{v:>6} 人")
    report = "\n".join(lines)

    out = REPORT_DIR / "数据质量报告.txt"
    out.write_text(report, encoding="utf-8")
    print(f"[5/5] 报告已生成：{out}")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-clean", action="store_true", help="只校验，不写库")
    args = parser.parse_args()

    df = load_raw()
    df, stats = clean(df)
    df = map_college(df)

    if args.no_clean:
        print("已跳过入库（--no-clean）")
        return

    try:
        inserted = insert_rows(df)
        log_import(stats["raw"], inserted, len(df) - inserted, "success")
    except Exception as e:
        log_import(stats["raw"], 0, 0, "failed", str(e))
        raise

    report = build_report(df, stats, inserted)
    print()
    print(report)

    # 入库后二次校验：库里的行数必须与内存一致
    db_count = query_one("SELECT COUNT(*) AS c FROM dwd_graduate")["c"]
    print()
    print(f"校验：数据库实际行数 {db_count}，内存有效行数 {len(df)} → "
          f"{'一致' if db_count == len(df) else '不一致，请检查'}")


if __name__ == "__main__":
    main()
