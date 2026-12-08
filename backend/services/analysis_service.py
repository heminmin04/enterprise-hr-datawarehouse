# -*- coding: utf-8 -*-
"""多维分析服务：交叉表、薪资统计、明细下钻、Excel 导出"""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill

from backend.utils.db import query_all, query_one

# 白名单：只有这些字段能参与分组，防止 SQL 注入
DIM_MAP = {
    "major": "g.major",
    "college": "c.college_name",
    "education": "g.education",
    "city": "g.city",
    "industry": "g.industry",
    "destination": "g.destination",
    "internship": "g.has_internship",
}
DIM_LABEL = {
    "major": "专业", "college": "学院", "education": "学历",
    "city": "城市", "industry": "行业", "destination": "毕业去向",
    "internship": "实习经历",
}

BASE_FROM = "FROM dwd_graduate g JOIN sys_college c ON g.college_id = c.id"


def _scope(college_id):
    if college_id:
        return "WHERE g.college_id = %s", [college_id]
    return "", []


def cross_table(dim1, dim2, college_id=None):
    """通用交叉表：两个维度的人数矩阵 + 行列合计"""
    if dim1 not in DIM_MAP or dim2 not in DIM_MAP:
        raise ValueError("不支持的维度")
    if dim1 == dim2:
        raise ValueError("两个维度不能相同")

    where, params = _scope(college_id)
    f1, f2 = DIM_MAP[dim1], DIM_MAP[dim2]
    rows = query_all(
        f"SELECT {f1} AS d1, {f2} AS d2, COUNT(*) AS n {BASE_FROM} {where} "
        f"GROUP BY {f1}, {f2}", params)

    row_names = sorted({r["d1"] for r in rows})
    col_names = sorted({r["d2"] for r in rows})
    matrix = [[0] * len(col_names) for _ in row_names]
    idx_r = {n: i for i, n in enumerate(row_names)}
    idx_c = {n: i for i, n in enumerate(col_names)}
    for r in rows:
        matrix[idx_r[r["d1"]]][idx_c[r["d2"]]] = r["n"]

    row_totals = [sum(row) for row in matrix]
    col_totals = [sum(matrix[i][j] for i in range(len(row_names))) for j in range(len(col_names))]

    return {
        "dim1": dim1, "dim2": dim2,
        "dim1_label": DIM_LABEL[dim1], "dim2_label": DIM_LABEL[dim2],
        "row_names": row_names, "col_names": col_names,
        "matrix": matrix, "row_totals": row_totals, "col_totals": col_totals,
        "grand_total": sum(row_totals),
    }


def salary_stats(dim, college_id=None, major=None):
    """按某维度统计薪资与满意度"""
    if dim not in DIM_MAP:
        raise ValueError("不支持的维度")
    where, params = _scope(college_id)
    if major:
        where = (where + " AND " if where else "WHERE ") + "g.major = %s"
        params.append(major)
    field = DIM_MAP[dim]
    rows = query_all(
        f"SELECT {field} AS name, COUNT(*) AS total, "
        f"ROUND(AVG(g.expect_salary),0) AS avg_salary, "
        f"MIN(g.expect_salary) AS min_salary, MAX(g.expect_salary) AS max_salary, "
        f"ROUND(AVG(g.satisfaction),2) AS avg_sat "
        f"{BASE_FROM} {where} GROUP BY {field} ORDER BY avg_salary DESC", params)
    return {
        "dim": dim, "dim_label": DIM_LABEL[dim],
        "rows": [{
            "name": r["name"], "total": r["total"],
            "avg_salary": int(r["avg_salary"] or 0),
            "min_salary": r["min_salary"], "max_salary": r["max_salary"],
            "avg_sat": float(r["avg_sat"] or 0),
        } for r in rows],
    }


def drill_detail(major, college_id=None):
    """下钻：某专业的去向、行业、薪资概览 + 样本明细"""
    where = "WHERE g.major = %s"
    params = [major]
    if college_id:
        where += " AND g.college_id = %s"
        params.append(college_id)

    summary = query_one(
        f"SELECT COUNT(*) AS total, SUM(g.is_employed) AS employed, "
        f"ROUND(AVG(g.expect_salary),0) AS avg_salary, ROUND(AVG(g.satisfaction),2) AS avg_sat "
        f"{BASE_FROM} {where}", params)
    destinations = query_all(
        f"SELECT g.destination AS name, COUNT(*) AS value {BASE_FROM} {where} "
        f"GROUP BY g.destination ORDER BY value DESC", params)
    industries = query_all(
        f"SELECT g.industry AS name, COUNT(*) AS value {BASE_FROM} {where} "
        f"GROUP BY g.industry ORDER BY value DESC", params)
    samples = query_all(
        f"SELECT g.graduate_id, g.gender, g.education, g.destination, g.industry, "
        f"g.expect_salary, g.city, g.satisfaction, g.has_internship "
        f"{BASE_FROM} {where} ORDER BY g.expect_salary DESC LIMIT 10", params)

    total = summary["total"] or 0
    return {
        "major": major,
        "summary": {
            "total": total,
            "employed": summary["employed"] or 0,
            "emp_rate": round((summary["employed"] or 0) / total * 100, 2) if total else 0,
            "avg_salary": int(summary["avg_salary"] or 0),
            "avg_sat": float(summary["avg_sat"] or 0),
        },
        "destinations": destinations,
        "industries": industries,
        "samples": samples,
    }


def export_excel(dim1, dim2, college_id=None):
    """把交叉表 + 薪资统计导出成一个 xlsx（内存生成，不落磁盘）"""
    cross = cross_table(dim1, dim2, college_id)
    salary = salary_stats(dim1, college_id)

    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="1F6FEB")

    ws = wb.active
    ws.title = "交叉分析"
    ws.append([f"{cross['dim1_label']} \\ {cross['dim2_label']}"] + cross["col_names"] + ["合计"])
    for c in ws[1]:
        c.font = head_font
        c.fill = head_fill
        c.alignment = Alignment(horizontal="center")

    for i, name in enumerate(cross["row_names"]):
        ws.append([name] + cross["matrix"][i] + [cross["row_totals"][i]])
    ws.append(["合计"] + cross["col_totals"] + [cross["grand_total"]])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    ws.column_dimensions["A"].width = 18
    for col in range(2, len(cross["col_names"]) + 3):
        ws.column_dimensions[chr(64 + col) if col <= 26 else "A"].width = 12

    ws2 = wb.create_sheet("薪资统计")
    ws2.append([f"维度（{salary['dim_label']}）", "样本数", "平均薪资", "最低", "最高", "平均满意度"])
    for c in ws2[1]:
        c.font = head_font
        c.fill = head_fill
        c.alignment = Alignment(horizontal="center")
    for r in salary["rows"]:
        ws2.append([r["name"], r["total"], r["avg_salary"], r["min_salary"], r["max_salary"], r["avg_sat"]])
    ws2.column_dimensions["A"].width = 18
    for col in "BCDEF":
        ws2.column_dimensions[col].width = 12

    bio = BytesIO()
    wb.save(bio)
    bio.seek(0)
    return bio
