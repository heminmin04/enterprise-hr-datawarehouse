# -*- coding: utf-8 -*-
"""
把 pandas 算好的 ADS 层 CSV 导入 MySQL。
在 database/ 下新增 ads_tables.sql，然后 Python 导入数据。
"""
import sys
from pathlib import Path

import pandas as pd
import pymysql

ROOT = Path(__file__).resolve().parent.parent
ADS = ROOT / "data" / "ads"

conn = pymysql.connect(
    host="localhost", port=3306,
    user="root", password="root",
    database="smart_employment", charset="utf8mb4",
    autocommit=True,
)
cur = conn.cursor()

# 建表 SQL
DDL = [
    """
    CREATE TABLE IF NOT EXISTS ads_board_kpi (
      stat_year INT, dept_id INT, dept_name VARCHAR(32),
      headcount INT, hire_cnt INT, quit_cnt INT,
      turnover_rate DOUBLE, avg_salary DOUBLE, total_payroll BIGINT,
      PRIMARY KEY (stat_year, dept_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS ads_board_recruit_funnel (
      quarter_str VARCHAR(8), dept_id INT, dept_name VARCHAR(32),
      applied_cnt INT, screen_pass_cnt INT, first_pass_cnt INT,
      second_pass_cnt INT, final_pass_cnt INT, offer_sent_cnt INT, onboard_cnt INT,
      screen_pass_rate DOUBLE, first_pass_rate DOUBLE, second_pass_rate DOUBLE,
      final_pass_rate DOUBLE, offer_accept_rate DOUBLE,
      PRIMARY KEY (quarter_str, dept_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS ads_board_retention (
      cohort_month VARCHAR(7), dept_id INT, dept_name VARCHAR(32),
      cohort_size INT,
      M1_rate DOUBLE, M3_rate DOUBLE, M6_rate DOUBLE, M12_rate DOUBLE,
      PRIMARY KEY (cohort_month, dept_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS ads_board_salary_stat (
      pay_year INT, dept_id INT, dept_name VARCHAR(32),
      headcount INT,
      avg_salary DOUBLE, median_salary DOUBLE,
      p25_salary DOUBLE, p75_salary DOUBLE, p90_salary DOUBLE,
      PRIMARY KEY (pay_year, dept_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS ads_board_perf_stat (
      perf_year INT, dept_id INT, dept_name VARCHAR(32),
      rated_headcount INT, avg_score DOUBLE,
      s_cnt INT, a_cnt INT, b_cnt INT, c_cnt INT, d_cnt INT,
      s_ratio DOUBLE, a_ratio DOUBLE,
      PRIMARY KEY (perf_year, dept_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
]

print("=== 建表 ===")
for ddl in DDL:
    cur.execute(ddl)
print("  5 张 ADS 表建好")

# 导入
tables = {
    "ads_board_kpi":         ["stat_year","dept_id","dept_name","headcount","hire_cnt","quit_cnt","turnover_rate","avg_salary","total_payroll"],
    "ads_board_recruit_funnel": ["quarter_str","dept_id","dept_name","applied_cnt","screen_pass_cnt","first_pass_cnt","second_pass_cnt","final_pass_cnt","offer_sent_cnt","onboard_cnt","screen_pass_rate","first_pass_rate","second_pass_rate","final_pass_rate","offer_accept_rate"],
    "ads_board_retention":   ["cohort_month","dept_id","dept_name","cohort_size","M1_rate","M3_rate","M6_rate","M12_rate"],
    "ads_board_salary_stat": ["pay_year","dept_id","dept_name","headcount","avg_salary","median_salary","p25_salary","p75_salary","p90_salary"],
    "ads_board_perf_stat":   ["perf_year","dept_id","dept_name","rated_headcount","avg_score","s_cnt","a_cnt","b_cnt","c_cnt","d_cnt","s_ratio","a_ratio"],
}

print("\n=== 导入 ADS CSV ===")
for tbl, cols in tables.items():
    csv_path = ADS / f"{tbl}.csv"
    if not csv_path.exists():
        print(f"  [跳过] {csv_path} 不存在")
        continue
    df = pd.read_csv(csv_path)
    placeholders = ",".join(["%s"] * len(cols))
    col_str = ",".join(cols)
    cur.execute(f"DELETE FROM {tbl}")
    batch = [tuple(df.loc[i, cols]) for i in range(len(df))]
    cur.executemany(f"INSERT INTO {tbl} ({col_str}) VALUES ({placeholders})", batch)
    print(f"  {tbl:30s} {len(df):6d} 行")

# 验证
print("\n=== 验证 ===")
cur.execute("SELECT COUNT(*) FROM ads_board_kpi")
print(f"  ads_board_kpi: {cur.fetchone()[0]} 行")
cur.execute("SELECT COUNT(*) FROM ads_board_recruit_funnel")
print(f"  ads_board_recruit_funnel: {cur.fetchone()[0]} 行")
cur.execute("SELECT COUNT(*) FROM ads_board_retention")
print(f"  ads_board_retention: {cur.fetchone()[0]} 行")
cur.execute("SELECT COUNT(*) FROM ads_board_salary_stat")
print(f"  ads_board_salary_stat: {cur.fetchone()[0]} 行")
cur.execute("SELECT COUNT(*) FROM ads_board_perf_stat")
print(f"  ads_board_perf_stat: {cur.fetchone()[0]} 行")

conn.close()
print("\n完成 ✓")
