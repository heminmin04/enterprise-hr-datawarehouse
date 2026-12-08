# -*- coding: utf-8 -*-
"""看板数据服务：所有 SQL 集中在这里，路由只做参数与权限"""

from backend.utils.db import query_all, query_one

EDUCATIONS = ["本科", "硕士", "博士"]

SALARY_BUCKETS = [
    (0, 6000, "6千以下"),
    (6000, 8000, "6-8千"),
    (8000, 10000, "8-10千"),
    (10000, 12000, "10-12千"),
    (12000, 15000, "12-15千"),
    (15000, 999999, "15千以上"),
]


def _filter(college_id=None, major=None, education=None):
    """拼装过滤条件，全部参数化，避免 SQL 注入"""
    conds, params = [], []
    if college_id:
        conds.append("g.college_id = %s")
        params.append(college_id)
    if major:
        conds.append("g.major = %s")
        params.append(major)
    if education:
        conds.append("g.education = %s")
        params.append(education)
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    return where, params


def get_summary(college_id=None, major=None, education=None):
    where, params = _filter(college_id, major, education)
    row = query_one(
        f"SELECT COUNT(*) AS total, SUM(g.is_employed) AS employed, "
        f"ROUND(AVG(g.expect_salary), 0) AS avg_salary, "
        f"ROUND(AVG(g.satisfaction), 2) AS avg_satisfaction "
        f"FROM dwd_graduate g {where}", params)
    total = row["total"] or 0
    employed = row["employed"] or 0
    return {
        "total": total,
        "employed": employed,
        "emp_rate": round(employed / total * 100, 2) if total else 0,
        "avg_salary": int(row["avg_salary"] or 0),
        "avg_satisfaction": float(row["avg_satisfaction"] or 0),
    }


def get_destinations(college_id=None, major=None, education=None):
    where, params = _filter(college_id, major, education)
    rows = query_all(
        f"SELECT g.destination AS name, COUNT(*) AS value FROM dwd_graduate g "
        f"{where} GROUP BY g.destination ORDER BY value DESC", params)
    return rows


def get_major_stats(college_id=None, major=None, education=None):
    where, params = _filter(college_id, major, education)
    rows = query_all(
        f"SELECT g.major AS name, COUNT(*) AS total, SUM(g.is_employed) AS employed, "
        f"ROUND(AVG(g.expect_salary), 0) AS avg_salary FROM dwd_graduate g "
        f"{where} GROUP BY g.major ORDER BY total DESC", params)
    return [{
        "name": r["name"], "total": r["total"],
        "emp_rate": round((r["employed"] or 0) / r["total"] * 100, 2),
        "avg_salary": int(r["avg_salary"] or 0),
    } for r in rows]


def get_industries(college_id=None, major=None, education=None):
    where, params = _filter(college_id, major, education)
    return query_all(
        f"SELECT g.industry AS name, COUNT(*) AS value FROM dwd_graduate g "
        f"{where} GROUP BY g.industry ORDER BY value DESC", params)


def get_salary_hist(college_id=None, major=None, education=None):
    where, params = _filter(college_id, major, education)
    counts = []
    for low, high, _ in SALARY_BUCKETS:
        row = query_one(
            f"SELECT COUNT(*) AS c FROM dwd_graduate g "
            f"{where + (' AND ' if where else 'WHERE ')}g.expect_salary >= %s AND g.expect_salary < %s",
            params + [low, high])
        counts.append(row["c"])
    return {"labels": [b[2] for b in SALARY_BUCKETS], "values": counts}


def get_cities(college_id=None, major=None, education=None):
    where, params = _filter(college_id, major, education)
    return query_all(
        f"SELECT g.city AS name, COUNT(*) AS value FROM dwd_graduate g "
        f"{where} GROUP BY g.city ORDER BY value DESC", params)


def get_internship_compare(college_id=None, major=None, education=None):
    where, params = _filter(college_id, major, education)
    rows = query_all(
        f"SELECT g.has_internship AS flag, COUNT(*) AS total, "
        f"ROUND(AVG(g.expect_salary), 0) AS avg_salary, "
        f"ROUND(AVG(g.satisfaction), 2) AS avg_satisfaction "
        f"FROM dwd_graduate g {where} GROUP BY g.has_internship", params)
    data = {r["flag"]: r for r in rows}
    y = data.get("Y", {"total": 0, "avg_salary": 0, "avg_satisfaction": 0})
    n = data.get("N", {"total": 0, "avg_salary": 0, "avg_satisfaction": 0})
    return {
        "labels": ["有实习", "无实习"],
        "total": [y["total"], n["total"]],
        "avg_salary": [int(y["avg_salary"] or 0), int(n["avg_salary"] or 0)],
        "avg_satisfaction": [float(y["avg_satisfaction"] or 0), float(n["avg_satisfaction"] or 0)],
    }


def get_education_stats(college_id=None, major=None, education=None):
    where, params = _filter(college_id, major, education)
    rows = query_all(
        f"SELECT g.education AS name, COUNT(*) AS total, SUM(g.is_employed) AS employed, "
        f"ROUND(AVG(g.expect_salary), 0) AS avg_salary FROM dwd_graduate g "
        f"{where} GROUP BY g.education", params)
    order = {e: i for i, e in enumerate(EDUCATIONS)}
    rows.sort(key=lambda r: order.get(r["name"], 99))
    return {
        "labels": [r["name"] for r in rows],
        "avg_salary": [int(r["avg_salary"] or 0) for r in rows],
        "emp_rate": [round((r["employed"] or 0) / r["total"] * 100, 2) for r in rows],
    }


def get_filters():
    return {
        "colleges": query_all("SELECT id, college_name FROM sys_college WHERE status = 1 ORDER BY id"),
        "majors": [r["major"] for r in query_all(
            "SELECT DISTINCT major FROM dwd_graduate ORDER BY major")],
        "educations": EDUCATIONS,
    }


def build_overview(college_id=None, major=None, education=None):
    return {
        "summary": get_summary(college_id, major, education),
        "destinations": get_destinations(college_id, major, education),
        "majors": get_major_stats(college_id, major, education),
        "industries": get_industries(college_id, major, education),
        "salary_hist": get_salary_hist(college_id, major, education),
        "cities": get_cities(college_id, major, education),
        "internship": get_internship_compare(college_id, major, education),
        "education_stats": get_education_stats(college_id, major, education),
    }
