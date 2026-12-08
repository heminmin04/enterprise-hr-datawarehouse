# -*- coding: utf-8 -*-
"""
用 pandas 模拟 Hive ADS 层指标计算
-----------------------------------
因为本机没有 Hive 集群，所以用 pandas 把 ADS 层的 5 张看板表算出来，
然后导入 MySQL 供 Flask 看板查询。
逻辑和 Hive SQL 里的完全一致（见 hive/04_ads_create.sql）。
"""
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "enterprise"
ADS = ROOT / "data" / "ads"
ADS.mkdir(parents=True, exist_ok=True)

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)

# ==================== 读取原始数据 ====================
print("=== 读取原始业务数据 ===")
dept = pd.read_csv(RAW / "hr_department.csv")
lvl  = pd.read_csv(RAW / "hr_job_level.csv")
emp  = pd.read_csv(RAW / "hr_employee.csv")
rec  = pd.read_csv(RAW / "hr_recruit.csv")
sal  = pd.read_csv(RAW / "hr_salary.csv")
perf = pd.read_csv(RAW / "hr_performance.csv")

for df, name in [(dept,"部门"),(lvl,"职级"),(emp,"员工"),(rec,"招聘"),(sal,"薪资"),(perf,"绩效")]:
    print(f"  {name}: {len(df)} 行")

# ==================== ADS-1：看板核心指标卡 ====================
print("\n=== ADS-1：核心指标卡（按年度 × 部门） ===")
emp["hire_date"]  = pd.to_datetime(emp["hire_date"])
emp["quit_date"]  = pd.to_datetime(emp["quit_date"])
emp["quit_year"]  = emp["quit_date"].dt.year
emp["hire_year"]  = emp["hire_date"].dt.year

sal["pay_month_dt"] = pd.to_datetime(sal["pay_date"])
sal["pay_year"]     = sal["pay_month_dt"].dt.year

rows_kpi = []
for year in range(2020, 2026):
    year_start = dt.date(year, 1, 1)
    year_end   = dt.date(year, 12, 31)

    # 年初在职：hire <= 年底前一天 AND (quit is null OR quit >= 年初)
    mask_hire_before = emp["hire_date"] < pd.Timestamp(year_start)
    mask_quit_after  = emp["quit_date"].isna() | (emp["quit_date"] >= pd.Timestamp(year_start))
    headcount_year = emp[mask_hire_before & mask_quit_after]

    # 年度入职
    hire_cnt_year = emp[(emp["hire_year"] == year)].shape[0]

    # 年度离职
    quit_cnt_year = emp[(emp["quit_year"] == year)].shape[0]

    # 部门拆分
    for did, dname in dept[["dept_id","dept_name"]].itertuples(index=False):
        hc_dept = headcount_year[headcount_year["dept_id"] == did]
        hc_cnt = len(hc_dept)
        h_dept = hire_cnt_year if False else emp[(emp["hire_year"]==year) & (emp["dept_id"]==did)].shape[0]
        q_dept = emp[(emp["quit_year"]==year) & (emp["dept_id"]==did)].shape[0]

        # 部门年度薪资
        sal_dept_year = sal[(sal["dept_id"]==did) & (sal["pay_year"]==year)]
        if len(sal_dept_year) > 0:
            avg_sal = round(sal_dept_year["net_salary"].mean(), 2)
            total_pay = sal_dept_year["net_salary"].sum()
        else:
            avg_sal = 0
            total_pay = 0

        turnover = round(q_dept / hc_cnt * 100, 2) if hc_cnt > 0 else 0

        rows_kpi.append({
            "stat_year": year, "dept_id": did, "dept_name": dname,
            "headcount": hc_cnt, "hire_cnt": h_dept, "quit_cnt": q_dept,
            "turnover_rate": turnover,
            "avg_salary": avg_sal, "total_payroll": total_pay,
        })

    # 全公司合计
    h_all = headcount_year.shape[0]
    s_all = sal[sal["pay_year"]==year]
    rows_kpi.append({
        "stat_year": year, "dept_id": 0, "dept_name": "全公司",
        "headcount": h_all, "hire_cnt": hire_cnt_year, "quit_cnt": quit_cnt_year,
        "turnover_rate": round(quit_cnt_year / h_all * 100, 2) if h_all>0 else 0,
        "avg_salary": round(s_all["net_salary"].mean(), 2) if len(s_all)>0 else 0,
        "total_payroll": int(s_all["net_salary"].sum()) if len(s_all)>0 else 0,
    })

kpi_df = pd.DataFrame(rows_kpi)
kpi_df.to_csv(ADS / "ads_board_kpi.csv", index=False, encoding="utf-8-sig")
print(f"  ADS-1 核心指标卡：{len(kpi_df)} 行")
print(kpi_df[kpi_df["dept_id"]==0].to_string(index=False))

# ==================== ADS-2：招聘漏斗看板（季度 × 部门） ====================
print("\n=== ADS-2：招聘漏斗看板（季度） ===")
rec["apply_date_dt"] = pd.to_datetime(rec["apply_date"])
rec["apply_year"] = rec["apply_date_dt"].dt.year
rec["apply_month"] = rec["apply_date_dt"].dt.month
rec["apply_q"] = rec["apply_month"].apply(lambda m: (m-1)//3 + 1)
rec["quarter_str"] = rec["apply_year"].astype(str) + "Q" + rec["apply_q"].astype(str)
rec = rec.merge(dept, left_on="target_dept_id", right_on="dept_id", how="left")

rows_funnel = []
for q, g in rec.groupby("quarter_str"):
    for did, dname in dept[["dept_id","dept_name"]].itertuples(index=False):
        sub = g[g["target_dept_id"]==did]
        if len(sub) == 0: continue
        applied = len(sub)
        scr = int(sub["screen_pass"].sum())
        f1  = int(sub["first_pass"].sum())
        f2  = int(sub["second_pass"].sum())
        fin = int(sub["final_pass"].sum())
        ofr = int(sub["offer_sent"].sum())
        onb = int((sub["final_result"]=="已入职").sum())

        rows_funnel.append({
            "quarter_str": q, "dept_id": did, "dept_name": dname,
            "applied_cnt": applied,
            "screen_pass_cnt": scr,
            "first_pass_cnt": f1,
            "second_pass_cnt": f2,
            "final_pass_cnt": fin,
            "offer_sent_cnt": ofr,
            "onboard_cnt": onb,
            "screen_pass_rate": round(scr/max(applied,1)*100, 2),
            "first_pass_rate":  round(f1 /max(scr,1)*100, 2),
            "second_pass_rate": round(f2 /max(f1,1)*100, 2),
            "final_pass_rate":  round(fin/max(f2,1)*100, 2),
            "offer_accept_rate":round(onb/max(ofr,1)*100, 2),
        })
    # 全公司
    applied = len(g)
    scr = int(g["screen_pass"].sum())
    f1  = int(g["first_pass"].sum())
    f2  = int(g["second_pass"].sum())
    fin = int(g["final_pass"].sum())
    ofr = int(g["offer_sent"].sum())
    onb = int((g["final_result"]=="已入职").sum())
    rows_funnel.append({
        "quarter_str": q, "dept_id": 0, "dept_name": "全公司",
        "applied_cnt": applied,
        "screen_pass_cnt": scr,
        "first_pass_cnt": f1,
        "second_pass_cnt": f2,
        "final_pass_cnt": fin,
        "offer_sent_cnt": ofr,
        "onboard_cnt": onb,
        "screen_pass_rate": round(scr/max(applied,1)*100, 2),
        "first_pass_rate":  round(f1 /max(scr,1)*100, 2),
        "second_pass_rate": round(f2 /max(f1,1)*100, 2),
        "final_pass_rate":  round(fin/max(f2,1)*100, 2),
        "offer_accept_rate":round(onb/max(ofr,1)*100, 2),
    })

funnel_df = pd.DataFrame(rows_funnel)
funnel_df.to_csv(ADS / "ads_board_recruit_funnel.csv", index=False, encoding="utf-8-sig")
print(f"  ADS-2 招聘漏斗：{len(funnel_df)} 行")
latest_q = funnel_df["quarter_str"].max()
print(f"  最新季度 {latest_q}（全公司）：")
print(funnel_df[(funnel_df["quarter_str"]==latest_q) & (funnel_df["dept_id"]==0)].to_string(index=False))

# ==================== ADS-3：入职留存 Cohort ====================
print("\n=== ADS-3：入职留存 Cohort ===")
emp["cohort_month"] = emp["hire_date"].dt.to_period("M").astype(str)

# 计算每个员工在职的总月数
def months_active(row):
    end = row["quit_date"] if pd.notna(row["quit_date"]) else pd.Timestamp("2025-12-31")
    return (end.year - row["hire_date"].year) * 12 + (end.month - row["hire_date"].month)

emp["tenure_months"] = emp.apply(months_active, axis=1)

rows_ret = []
for cm, g in emp.groupby("cohort_month"):
    if cm < "2020-01" or cm > "2025-12": continue
    for did, dname in dept[["dept_id","dept_name"]].itertuples(index=False):
        sub = g[g["dept_id"]==did]
        cs = len(sub)
        if cs == 0: continue
        rows_ret.append({
            "cohort_month": cm, "dept_id": did, "dept_name": dname,
            "cohort_size": cs,
            "M1_rate":  round((sub["tenure_months"]>=1).mean()*100, 2),
            "M3_rate":  round((sub["tenure_months"]>=3).mean()*100, 2),
            "M6_rate":  round((sub["tenure_months"]>=6).mean()*100, 2),
            "M12_rate": round((sub["tenure_months"]>=12).mean()*100, 2),
        })

ret_df = pd.DataFrame(rows_ret).sort_values("cohort_month", ascending=False)
ret_df.to_csv(ADS / "ads_board_retention.csv", index=False, encoding="utf-8-sig")
print(f"  ADS-3 留存 Cohort：{len(ret_df)} 行")

# ==================== ADS-4：薪资分位看板（年度 × 部门） ====================
print("\n=== ADS-4：薪资分位看板 ===")
rows_sal = []
for year in [2024, 2025]:
    sy = sal[sal["pay_year"]==year]
    for did, dname in dept[["dept_id","dept_name"]].itertuples(index=False):
        sub = sy[sy["dept_id"]==did]["net_salary"]
        if len(sub) < 10: continue
        rows_sal.append({
            "pay_year": year, "dept_id": did, "dept_name": dname,
            "headcount": sy[sy["dept_id"]==did]["emp_id"].nunique(),
            "avg_salary": round(sub.mean(), 2),
            "median_salary": round(sub.median(), 2),
            "p25_salary": round(sub.quantile(0.25), 2),
            "p75_salary": round(sub.quantile(0.75), 2),
            "p90_salary": round(sub.quantile(0.90), 2),
        })

sal_stat_df = pd.DataFrame(rows_sal)
sal_stat_df.to_csv(ADS / "ads_board_salary_stat.csv", index=False, encoding="utf-8-sig")
print(f"  ADS-4 薪资分位：{len(sal_stat_df)} 行")
print(sal_stat_df[sal_stat_df["pay_year"]==2025].to_string(index=False))

# ==================== ADS-5：绩效看板 ====================
print("\n=== ADS-5：绩效看板 ===")
perf = perf.merge(dept[["dept_id","dept_name"]], on="dept_id", how="left")
rows_perf = []
for year in [2024, 2025]:
    for did, dname in dept[["dept_id","dept_name"]].itertuples(index=False):
        sub = perf[(perf["perf_year"]==year) & (perf["dept_id"]==did)]
        if len(sub) < 5: continue
        sc = len(sub)
        rows_perf.append({
            "perf_year": year, "dept_id": did, "dept_name": dname,
            "rated_headcount": sc,
            "avg_score": round(sub["perf_score"].mean(), 2),
            "s_cnt": int((sub["perf_rating"]=="S").sum()),
            "a_cnt": int((sub["perf_rating"]=="A").sum()),
            "b_cnt": int((sub["perf_rating"]=="B").sum()),
            "c_cnt": int((sub["perf_rating"]=="C").sum()),
            "d_cnt": int((sub["perf_rating"]=="D").sum()),
            "s_ratio": round((sub["perf_rating"]=="S").mean()*100, 2),
            "a_ratio": round((sub["perf_rating"]=="A").mean()*100, 2),
        })

perf_df = pd.DataFrame(rows_perf)
perf_df.to_csv(ADS / "ads_board_perf_stat.csv", index=False, encoding="utf-8-sig")
print(f"  ADS-5 绩效看板：{len(perf_df)} 行")

# ==================== 汇总 ====================
print(f"\n=== ADS 层产出完成，{len(list(ADS.glob('*.csv')))} 张表 ===")
for f in sorted(ADS.glob("*.csv")):
    size_kb = f.stat().st_size / 1024
    nrows = sum(1 for _ in open(f, encoding="utf-8-sig")) - 1
    print(f"  {f.name:35s} {nrows:6d} 行  {size_kb:6.1f} KB")
