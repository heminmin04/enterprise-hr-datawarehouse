# -*- coding: utf-8 -*-
"""
生成模拟企业 HR 业务原始数据（模拟从企业 MySQL 业务库导出的 CSV）。
场景：一家 3,000 人规模的中型科技公司，业务周期 2020-01 ~ 2025-12。
输出到 data/raw/enterprise/ 下 6 张 CSV：
  hr_department.csv   部门表（稳定维度）
  hr_job_level.csv    职级表（稳定维度）
  hr_employee.csv     员工主表（带入职/离职日期）
  hr_recruit.csv      招聘记录表（漏斗）
  hr_salary.csv       月度薪资流水
  hr_performance.csv    季度绩效
"""
import os
import random
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

# ==================== 配置 ====================
random.seed(42)
np.random.seed(42)

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "raw" / "enterprise"
OUT_DIR.mkdir(parents=True, exist_ok=True)

START_DATE = dt.date(2020, 1, 1)
END_DATE = dt.date(2025, 12, 31)

# 8 个部门 + 部门 ID
DEPARTMENTS = [
    (10, "研发中心",   "技术",   "北京"),
    (11, "产品部",     "产品",   "北京"),
    (12, "运营部",     "运营",   "上海"),
    (13, "市场部",     "市场",   "上海"),
    (14, "人力资源部", "职能",   "北京"),
    (15, "财务部",     "职能",   "北京"),
    (16, "行政部",     "职能",   "北京"),
    (17, "技术支持部", "技术",   "深圳"),
]

# 职级 + 对应薪资区间（月薪，税前）
JOB_LEVELS = [
    ("P4", "初级工程师",   6000,  9000,  0.30),
    ("P5", "工程师",       9000, 14000,  0.40),
    ("P6", "高级工程师",  14000, 22000,  0.20),
    ("P7", "技术专家",    22000, 35000,  0.08),
    ("P8", "总监",        35000, 60000,  0.02),
]

# 招聘漏斗各节点通过率（影响 offer 数）
# 节点顺序：投递 → 初筛 → 一面 → 二面 → 终面 → offer
FUNNEL_RATES = {
    "初筛通过":  0.35,
    "一面通过":  0.50,
    "二面通过":  0.60,
    "终面通过":  0.70,
    "发 offer":  0.85,  # 发了 offer 后入职率
}

# 每年招聘规模（offer 数）
HIRE_PER_YEAR = {2020: 480, 2021: 520, 2022: 560, 2023: 600, 2024: 640, 2025: 680}
# 每年离职率（基于年初在职人数）
QUIT_RATE_PER_YEAR = {2020: 0.12, 2021: 0.14, 2022: 0.16, 2023: 0.15, 2024: 0.13, 2025: 0.11}

# ==================== 工具函数 ====================
def random_date(start: dt.date, end: dt.date) -> dt.date:
    delta = (end - start).days
    return start + dt.timedelta(days=random.randint(0, max(delta, 1)))

def randi(a, b):
    return random.randint(a, b)

def randf(a, b, decimals=2):
    return round(random.uniform(a, b), decimals)

def weighted_choice(items):
    """items: [(v, weight), ...]"""
    vals, weights = zip(*items)
    return random.choices(vals, weights=weights)[0]

# ==================== 1. 部门表 ====================
def gen_departments():
    rows = []
    for did, name, dept_type, city in DEPARTMENTS:
        rows.append({
            "dept_id": did,
            "dept_name": name,
            "dept_type": dept_type,
            "city": city,
        })
    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "hr_department.csv", index=False, encoding="utf-8-sig")
    print(f"[部门表] {len(df)} 行")
    return df

# ==================== 2. 职级表 ====================
def gen_job_levels():
    rows = []
    for i, (level, title, lo, hi, _) in enumerate(JOB_LEVELS):
        rows.append({
            "level_code": level,
            "level_title": title,
            "min_salary": lo,
            "max_salary": hi,
            "sort_order": i + 1,
        })
    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "hr_job_level.csv", index=False, encoding="utf-8-sig")
    print(f"[职级表] {len(df)} 行")
    return df

# ==================== 3. 员工表 + 招聘记录表 ====================
def gen_employees_and_recruits():
    """
    先生成招聘记录（从投递到 offer），再生成员工记录。
    员工来源 = 2019 年底已在职（seed）+ 每年招聘入职。
    """
    recruit_rows = []
    employee_rows = []
    emp_id = 10000001

    # ---- 先造 2019 年底已在职的员工（种子，约 900 人，模拟老员工）----
    seed_count = 900
    for _ in range(seed_count):
        dept = random.choice(DEPARTMENTS)
        level = weighted_choice([(l, w) for l, _, _, _, w in JOB_LEVELS])
        hire_date = random_date(dt.date(2017, 1, 1), dt.date(2019, 12, 31))
        employee_rows.append({
            "emp_id": emp_id,
            "emp_no": f"E{emp_id}",
            "emp_name": f"员工{emp_id}",
            "gender": random.choice(["男", "女"]),
            "age": randi(24, 55),
            "dept_id": dept[0],
            "level_code": level,
            "hire_date": hire_date.isoformat(),
            "quit_date": None,          # 先都设为在职，后面批量处理离职
            "status": "在职",
            "source_type": "社会招聘",
        })
        emp_id += 1

    # ---- 逐年招聘 ----
    for year in range(2020, 2026):
        offers_this_year = HIRE_PER_YEAR[year]
        # 漏斗反向：offer 数 → 终面通过 → 二面 → 一面 → 初筛 → 投递
        applied = int(offers_this_year / FUNNEL_RATES["初筛通过"]
                               / FUNNEL_RATES["一面通过"]
                               / FUNNEL_RATES["二面通过"]
                               / FUNNEL_RATES["终面通过"]
                               / FUNNEL_RATES["发 offer"] * 1.2)   # 多造一点，有 reject

        base_date = dt.date(year, 1, 1)
        end_date  = dt.date(year, 12, 31)

        for _ in range(applied):
            applied_dt = random_date(base_date, end_date)
            candidate_id = f"C{randi(100000, 999999)}"
            dept = random.choice(DEPARTMENTS)
            target_level = weighted_choice([(l, w) for l, _, _, _, w in JOB_LEVELS])
            source = random.choice(["BOSS直聘", "拉勾网", "内推", "校招", "猎头"])

            # 模拟漏斗推进，有概率在每一步挂掉
            stages = []
            cur_dt = applied_dt
            passed = {"初筛通过": False, "一面通过": False, "二面通过": False, "终面通过": False, "发 offer": False}

            # 初筛
            cur_dt += dt.timedelta(days=randi(1, 3))
            pass_screen = random.random() < FUNNEL_RATES["初筛通过"]
            stages.append({"stage": "投递",      "pass": True,  "date": applied_dt.isoformat()})
            stages.append({"stage": "初筛",      "pass": pass_screen, "date": cur_dt.isoformat()})
            if not pass_screen:
                recruit_rows.append(_build_recruit(candidate_id, dept, target_level, source, applied_dt, stages, "未通过"))
                continue

            # 一面
            cur_dt += dt.timedelta(days=randi(2, 5))
            pass_f1 = random.random() < FUNNEL_RATES["一面通过"]
            stages.append({"stage": "一面", "pass": pass_f1, "date": cur_dt.isoformat()})
            if not pass_f1:
                recruit_rows.append(_build_recruit(candidate_id, dept, target_level, source, applied_dt, stages, "未通过"))
                continue

            # 二面
            cur_dt += dt.timedelta(days=randi(3, 7))
            pass_f2 = random.random() < FUNNEL_RATES["二面通过"]
            stages.append({"stage": "二面", "pass": pass_f2, "date": cur_dt.isoformat()})
            if not pass_f2:
                recruit_rows.append(_build_recruit(candidate_id, dept, target_level, source, applied_dt, stages, "未通过"))
                continue

            # 终面
            cur_dt += dt.timedelta(days=randi(3, 10))
            pass_final = random.random() < FUNNEL_RATES["终面通过"]
            stages.append({"stage": "终面", "pass": pass_final, "date": cur_dt.isoformat()})
            if not pass_final:
                recruit_rows.append(_build_recruit(candidate_id, dept, target_level, source, applied_dt, stages, "未通过"))
                continue

            # 发 offer + 是否接受
            cur_dt += dt.timedelta(days=randi(1, 4))
            pass_offer = random.random() < FUNNEL_RATES["发 offer"]
            stages.append({"stage": "offer", "pass": pass_offer, "date": cur_dt.isoformat()})

            if pass_offer:
                # 入职
                hire_dt = cur_dt + dt.timedelta(days=randi(7, 30))
                employee_rows.append({
                    "emp_id": emp_id,
                    "emp_no": f"E{emp_id}",
                    "emp_name": f"员工{emp_id}",
                    "gender": random.choice(["男", "女"]),
                    "age": randi(22, 45),
                    "dept_id": dept[0],
                    "level_code": target_level,
                    "hire_date": hire_dt.isoformat(),
                    "quit_date": None,
                    "status": "在职",
                    "source_type": source,
                })
                recruit_rows.append(_build_recruit(candidate_id, dept, target_level, source, applied_dt, stages, "已入职", emp_id))
                emp_id += 1
            else:
                recruit_rows.append(_build_recruit(candidate_id, dept, target_level, source, applied_dt, stages, "放弃offer"))

    # ---- 逐年处理离职 ----
    emp_df = pd.DataFrame(employee_rows)
    for year in range(2020, 2026):
        rate = QUIT_RATE_PER_YEAR[year]
        # 筛出该年初在职且 hire_date < year+1-01-01 的员工
        year_start = dt.date(year, 1, 1)
        year_end   = dt.date(year, 12, 31)
        candidates = emp_df[
            (emp_df["status"] == "在职") &
            (emp_df["hire_date"] < year_start.isoformat())
        ].index.tolist()
        quit_count = int(len(candidates) * rate)
        quit_idx = random.sample(candidates, min(quit_count, len(candidates)))
        for idx in quit_idx:
            quit_dt = random_date(year_start, year_end)
            emp_df.at[idx, "quit_date"] = quit_dt.isoformat()
            emp_df.at[idx, "status"] = "离职"

    # 写出
    emp_df.to_csv(OUT_DIR / "hr_employee.csv", index=False, encoding="utf-8-sig")
    rec_df = pd.DataFrame(recruit_rows)
    rec_df.to_csv(OUT_DIR / "hr_recruit.csv", index=False, encoding="utf-8-sig")

    print(f"[员工表] {len(emp_df)} 行  在职={sum(emp_df['status']=='在职')}  离职={sum(emp_df['status']=='离职')}")
    print(f"[招聘表] {len(rec_df)} 行  已入职={sum(rec_df['final_result']=='已入职')}")

    return emp_df, rec_df


def _build_recruit(candidate_id, dept, target_level, source, applied_dt, stages, result, emp_id=None):
    """
    stages 每一项是 {"stage": str, "pass": bool, "date": str}
    索引约定：0=投递, 1=初筛, 2=一面, 3=二面, 4=终面, 5=offer
    如果在中间挂掉，stages 只到那一步，后面用默认 0 填充。
    """
    idx = {"投递": 0, "初筛": 1, "一面": 2, "二面": 3, "终面": 4, "offer": 5}
    stage_pass = [0, 0, 0, 0, 0, 0]
    for s in stages:
        i = idx.get(s["stage"], -1)
        if 0 <= i < 6 and s["pass"]:
            stage_pass[i] = 1
    return {
        "recruit_id": f"R{randi(100000000, 999999999)}",
        "candidate_id": candidate_id,
        "emp_id": emp_id,
        "target_dept_id": dept[0],
        "target_level": target_level,
        "source_channel": source,
        "apply_date": applied_dt.isoformat(),
        "screen_pass": stage_pass[1],
        "first_pass":  stage_pass[2],
        "second_pass": stage_pass[3],
        "final_pass":  stage_pass[4],
        "offer_sent":  stage_pass[5],
        "final_result": result,
    }

# ==================== 4. 薪资流水 ====================
def gen_salary(emp_df: pd.DataFrame):
    rows = []
    for _, emp in emp_df.iterrows():
        level = emp["level_code"]
        lo, hi = next((lo, hi) for l, _, lo, hi, _ in JOB_LEVELS if l == level)
        # 起薪在该职级区间内随机
        base_salary = randi(lo, hi)
        # 入职月份
        hire = dt.date.fromisoformat(emp["hire_date"])
        quit = dt.date.fromisoformat(emp["quit_date"]) if emp["quit_date"] else END_DATE

        # 逐年跑，年底有 5-15% 加薪
        salary = base_salary
        cur_year = hire.year
        cur_month = hire.month
        while cur_year * 100 + cur_month <= quit.year * 100 + quit.month:
            # 在职才有薪资
            if cur_year * 100 + cur_month >= 202001:   # 2020 年起才有记录（数仓分析期）
                rows.append({
                    "salary_id": f"S{emp['emp_id']}{cur_year}{cur_month:02d}",
                    "emp_id": emp["emp_id"],
                    "dept_id": emp["dept_id"],
                    "level_code": level,
                    "pay_year": cur_year,
                    "pay_month": cur_month,
                    "base_salary": salary,
                    "performance_bonus": randi(0, 3000),
                    "overtime_pay": randi(0, 2000),
                    "deduct_tax": randi(500, 3000),
                    "deduct_social": randi(1200, 2500),
                    "net_salary": salary + randi(0, 5000) - randi(1700, 5500),
                    "pay_date": f"{cur_year}-{cur_month:02d}-15",
                })
            # 每年 1 月加薪
            if cur_month == 12:
                cur_year += 1
                cur_month = 1
                salary = int(salary * random.uniform(1.05, 1.15))
            else:
                cur_month += 1

    df = pd.DataFrame(rows)
    df = df.sort_values(["emp_id", "pay_year", "pay_month"])
    df.to_csv(OUT_DIR / "hr_salary.csv", index=False, encoding="utf-8-sig")
    print(f"[薪资流水] {len(df)} 行")
    return df

# ==================== 5. 绩效 ====================
def gen_performance(emp_df: pd.DataFrame):
    ratings = ["S", "A", "B", "C", "D"]
    weights = [0.05, 0.20, 0.50, 0.20, 0.05]

    rows = []
    quarter_months = [(1, "Q1"), (4, "Q2"), (7, "Q3"), (10, "Q4")]

    for _, emp in emp_df.iterrows():
        hire = dt.date.fromisoformat(emp["hire_date"])
        quit = dt.date.fromisoformat(emp["quit_date"]) if emp["quit_date"] else END_DATE

        for year in range(max(hire.year, 2020), min(quit.year, 2025) + 1):
            for start_month, qtr in quarter_months:
                # 入职或离职那年，跳过不完整的季度
                if year == hire.year and start_month + 2 < hire.month:
                    continue
                if year == quit.year and start_month > quit.month:
                    continue
                rating = random.choices(ratings, weights=weights)[0]
                score = {"S": 95, "A": 85, "B": 75, "C": 65, "D": 55}[rating] + randf(-2, 2)
                rows.append({
                    "perf_id": f"P{emp['emp_id']}{year}{qtr}",
                    "emp_id": emp["emp_id"],
                    "dept_id": emp["dept_id"],
                    "perf_year": year,
                    "perf_quarter": qtr,
                    "perf_score": round(score, 1),
                    "perf_rating": rating,
                    "bonus": int({"S": 5000, "A": 3000, "B": 1500, "C": 500, "D": 0}[rating]),
                })

    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "hr_performance.csv", index=False, encoding="utf-8-sig")
    print(f"[绩效] {len(df)} 行")
    return df

# ==================== 主流程 ====================
if __name__ == "__main__":
    print("=== 生成模拟企业 HR 业务数据 ===")
    gen_departments()
    gen_job_levels()
    emp_df, rec_df = gen_employees_and_recruits()
    gen_salary(emp_df)
    gen_performance(emp_df)

    # 汇总
    print("\n=== 汇总 ===")
    for f in sorted(OUT_DIR.glob("*.csv")):
        size_kb = f.stat().st_size / 1024
        print(f"  {f.name:30s}  {size_kb:7.1f} KB")
    print(f"\n输出目录：{OUT_DIR}")
    print(f"共 {len(list(OUT_DIR.glob('*.csv')))} 张表")
