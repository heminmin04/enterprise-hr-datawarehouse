# -*- coding: utf-8 -*-
"""
ADS 层数据服务 —— 直接查 ads_board_* 表
和 hive/04_ads_create.sql 中的 ADS 应用层表一一对应。
"""
from ..utils.db import get_cursor


def _dept_filter(dept_id):
    """权限过滤：学院角色强制锁本院，校级可看全部 (0=全公司)。"""
    if dept_id is None or dept_id == 0:
        return ""
    return f" AND dept_id = {dept_id} "


def get_kpi(year=2025, dept_id=None):
    """核心指标卡：在职、年度入职、年度离职、离职率、均薪、薪资总额。"""
    with get_cursor() as cur:
        sql = f"""
            SELECT dept_id, dept_name, headcount, hire_cnt, quit_cnt,
                   turnover_rate, avg_salary, total_payroll
            FROM ads_board_kpi
            WHERE stat_year = %s {_dept_filter(dept_id)}
            ORDER BY dept_id ASC
        """
        cur.execute(sql, (year,))
        rows = cur.fetchall()

    # 全公司 + 各部门
    total = next((r for r in rows if r["dept_id"] == 0), None)
    depts = [r for r in rows if r["dept_id"] != 0]
    return {
        "year": year,
        "total": total,
        "depts": depts,
    }


def get_funnel(quarter=None, dept_id=None, top_n=6):
    """招聘漏斗：返回最新 N 个季度 + 每季度全公司漏斗节点数。"""
    with get_cursor() as cur:
        if quarter:
            sql = f"""
                SELECT quarter_str, applied_cnt, screen_pass_cnt, first_pass_cnt,
                       second_pass_cnt, final_pass_cnt, offer_sent_cnt, onboard_cnt,
                       screen_pass_rate, first_pass_rate, second_pass_rate,
                       final_pass_rate, offer_accept_rate
                FROM ads_board_recruit_funnel
                WHERE quarter_str = %s {_dept_filter(dept_id)}
                ORDER BY quarter_str DESC
            """
            cur.execute(sql, (quarter,))
        else:
            sql = f"""
                SELECT quarter_str, applied_cnt, screen_pass_cnt, first_pass_cnt,
                       second_pass_cnt, final_pass_cnt, offer_sent_cnt, onboard_cnt,
                       screen_pass_rate, first_pass_rate, second_pass_rate,
                       final_pass_rate, offer_accept_rate
                FROM ads_board_recruit_funnel
                WHERE dept_id = 0
                ORDER BY quarter_str DESC
                LIMIT {top_n}
            """
            cur.execute(sql)
        rows = cur.fetchall()

    rows.reverse()   # 升序方便画图
    return rows


def get_retention(dept_id=None, top_n=8):
    """入职留存：最近 N 个 cohort 的 M1/M3/M6/M12 留存率。

    当 dept_id=None 或 0 时，聚合所有部门（表里没有 dept_id=0 全公司行）。
    """
    with get_cursor() as cur:
        if dept_id and dept_id != 0:
            sql = f"""
                SELECT cohort_month, cohort_size,
                       M1_rate, M3_rate, M6_rate, M12_rate
                FROM ads_board_retention
                WHERE dept_id = %s
                ORDER BY cohort_month DESC
                LIMIT {top_n}
            """
            cur.execute(sql, (dept_id,))
            rows = cur.fetchall()
        else:
            # 全公司：查所有部门后按 cohort_month 加权聚合
            sql = f"""
                SELECT cohort_month, dept_id, cohort_size,
                       M1_rate, M3_rate, M6_rate, M12_rate
                FROM ads_board_retention
                ORDER BY cohort_month DESC
                LIMIT 200
            """
            cur.execute(sql)
            all_rows = cur.fetchall()
            # 加权平均
            agg = {}
            for r in all_rows:
                cm = r["cohort_month"]
                if cm not in agg:
                    agg[cm] = {"cohort_size": 0, "wM1": 0, "wM3": 0, "wM6": 0, "wM12": 0}
                w = r["cohort_size"]
                agg[cm]["cohort_size"] += w
                agg[cm]["wM1"]  += r["M1_rate"]  * w
                agg[cm]["wM3"]  += r["M3_rate"]  * w
                agg[cm]["wM6"]  += r["M6_rate"]  * w
                agg[cm]["wM12"] += r["M12_rate"] * w

            rows = []
            for cm, a in sorted(agg.items(), reverse=True)[:top_n]:
                w = a["cohort_size"] or 1
                rows.append({
                    "cohort_month": cm,
                    "cohort_size": a["cohort_size"],
                    "M1_rate":  round(a["wM1"] / w, 2),
                    "M3_rate":  round(a["wM3"] / w, 2),
                    "M6_rate":  round(a["wM6"] / w, 2),
                    "M12_rate": round(a["wM12"] / w, 2),
                })

    rows.reverse()
    return rows


def get_salary_stat(year=2025):
    """薪资分位：按部门的均薪、中位数、25/75/90 分位。"""
    with get_cursor() as cur:
        sql = """
            SELECT dept_name, headcount, avg_salary, median_salary,
                   p25_salary, p75_salary, p90_salary
            FROM ads_board_salary_stat
            WHERE pay_year = %s
            ORDER BY avg_salary DESC
        """
        cur.execute(sql, (year,))
        return cur.fetchall()


def get_perf_stat(year=2025):
    """绩效评级分布：按部门的 S/A/B/C/D 占比。"""
    with get_cursor() as cur:
        sql = """
            SELECT dept_name, rated_headcount, avg_score,
                   s_ratio, a_ratio,
                   s_cnt, a_cnt, b_cnt, c_cnt, d_cnt
            FROM ads_board_perf_stat
            WHERE perf_year = %s
            ORDER BY avg_score DESC
        """
        cur.execute(sql, (year,))
        return cur.fetchall()


def get_kpi_years():
    """筛选器：可用的统计年份。"""
    with get_cursor() as cur:
        cur.execute("SELECT DISTINCT stat_year FROM ads_board_kpi ORDER BY stat_year DESC")
        return [r["stat_year"] for r in cur.fetchall()]


def get_funnel_quarters():
    """筛选器：可用的季度。"""
    with get_cursor() as cur:
        cur.execute("SELECT DISTINCT quarter_str FROM ads_board_recruit_funnel ORDER BY quarter_str DESC")
        return [r["quarter_str"] for r in cur.fetchall()]
