# -*- coding: utf-8 -*-
"""数据管理服务：上传校验、清洗、增量导入、导入记录"""
import io
from datetime import datetime

import pandas as pd

from backend.utils.db import get_cursor, query_all, query_one

REQUIRED_COLUMNS = ["ID", "性别", "专业", "学历", "毕业去向", "就业行业",
                    "期望薪资", "工作城市", "满意度评分", "是否有实习经历"]
EMPLOYED_DESTINATIONS = {"就业", "创业", "公务员", "自由职业"}
VALID_GENDER = {"男", "女"}
VALID_EDUCATION = {"本科", "硕士", "博士"}


def read_csv_bytes(raw: bytes):
    """上传文件可能是 UTF-8 也可能是 GBK，两种都试"""
    last_err = None
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc)
            df.columns = [c.strip() for c in df.columns]
            return df, enc
        except Exception as e:
            last_err = e
    raise ValueError(f"文件无法解析为 CSV：{last_err}")


def validate(df):
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"缺少必需字段：{', '.join(missing)}")
    return True


def clean(df):
    raw_count = len(df)
    for col in df.columns:
        if pd.api.types.is_string_dtype(df[col]):
            df[col] = df[col].astype(str).str.strip()

    df = df.drop_duplicates(subset=["ID"], keep="first")
    dup_removed = raw_count - len(df)

    for col in ("ID", "期望薪资", "满意度评分"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    before = len(df)
    df = df.dropna(subset=["ID", "专业", "学历", "毕业去向", "期望薪资", "满意度评分"])
    null_dropped = before - len(df)

    before = len(df)
    df = df[df["性别"].isin(VALID_GENDER) & df["学历"].isin(VALID_EDUCATION)]
    enum_dropped = before - len(df)

    before = len(df)
    df = df[(df["期望薪资"] > 0) & (df["期望薪资"] <= 100000)]
    df = df[(df["满意度评分"] >= 1) & (df["满意度评分"] <= 5)]
    outlier_dropped = before - len(df)

    stats = {
        "raw": raw_count, "valid": len(df), "dup": dup_removed,
        "null": null_dropped, "enum": enum_dropped, "outlier": outlier_dropped,
    }
    return df, stats


def college_mapping():
    rows = query_all(
        "SELECT m.major_name, c.id AS college_id FROM dim_major_college m "
        "JOIN sys_college c ON m.college_code = c.college_code")
    return {r["major_name"]: r["college_id"] for r in rows}


def import_dataframe(df, source_file, operator_id=None):
    """增量导入：graduate_id 已存在则跳过（依赖唯一键）"""
    mapping = college_mapping()
    unknown = sorted(set(df["专业"]) - set(mapping))
    if unknown:
        raise ValueError(f"专业未配置学院映射：{', '.join(unknown)}")

    rows = []
    for r in df.itertuples(index=False):
        rows.append((
            int(r.ID), r.性别, r.专业, mapping[r.专业], r.学历, r.毕业去向,
            r.就业行业, int(r.期望薪资), r.工作城市, int(r.满意度评分),
            1 if r.毕业去向 in EMPLOYED_DESTINATIONS else 0,
            "Y" if r.是否有实习经历 == "是" else "N",
            source_file,
        ))

    sql = ("INSERT IGNORE INTO dwd_graduate (graduate_id, gender, major, college_id, education, "
           "destination, industry, expect_salary, city, satisfaction, is_employed, "
           "has_internship, source_file) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)")

    with get_cursor(commit=True) as cur:
        cur.executemany(sql, rows)
        inserted = cur.rowcount
    return inserted, len(rows) - inserted


def log_import(file_name, data_type, total, success, fail, status, operator_id=None, error_msg=""):
    with get_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO data_import_log (file_name, data_type, total_rows, success_rows, "
            "fail_rows, status, error_msg, operator_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (file_name, data_type, total, success, fail, status, (error_msg or "")[:1000], operator_id),
        )
        return cur.lastrowid


def list_imports(limit=30):
    return query_all(
        "SELECT id, file_name, data_type, total_rows, success_rows, fail_rows, status, "
        "error_msg, operator_id, created_at FROM data_import_log ORDER BY id DESC LIMIT %s",
        (limit,))


def dataset_overview():
    row = query_one("SELECT COUNT(*) AS total, MIN(created_at) AS first_at, MAX(created_at) AS last_at "
                    "FROM dwd_graduate")
    return row
