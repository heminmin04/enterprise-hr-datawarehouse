# -*- coding: utf-8 -*-
"""多维分析接口：交叉表 / 薪资统计 / 下钻 / 导出"""
from urllib.parse import quote

from flask import Blueprint, request, session, send_file

from backend.services import analysis_service
from backend.utils.auth import login_required
from backend.utils.response import ok, fail

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api/analysis")


def _college_id():
    """学院角色强制锁定本院"""
    if session.get("role") == "college":
        return session.get("college_id")
    raw = request.args.get("college_id")
    return int(raw) if raw and raw.isdigit() else None


@analysis_bp.get("/cross")
@login_required
def cross():
    try:
        dim1 = request.args.get("dim1", "major")
        dim2 = request.args.get("dim2", "industry")
        return ok(analysis_service.cross_table(dim1, dim2, _college_id()))
    except ValueError as e:
        return fail(str(e))
    except Exception as e:
        return fail(f"交叉分析失败：{e}", 500)


@analysis_bp.get("/salary")
@login_required
def salary():
    try:
        dim = request.args.get("dim", "city")
        major = request.args.get("major") or None
        return ok(analysis_service.salary_stats(dim, _college_id(), major))
    except ValueError as e:
        return fail(str(e))
    except Exception as e:
        return fail(f"薪资统计失败：{e}", 500)


@analysis_bp.get("/drill")
@login_required
def drill():
    try:
        major = request.args.get("major")
        if not major:
            return fail("缺少 major 参数")
        return ok(analysis_service.drill_detail(major, _college_id()))
    except Exception as e:
        return fail(f"下钻失败：{e}", 500)


@analysis_bp.get("/export")
@login_required
def export():
    try:
        dim1 = request.args.get("dim1", "major")
        dim2 = request.args.get("dim2", "industry")
        bio = analysis_service.export_excel(dim1, dim2, _college_id())
        fname = f"就业分析_{dim1}_{dim2}.xlsx"
        return send_file(
            bio,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=fname,
            max_age=0,
        )
    except Exception as e:
        return fail(f"导出失败：{e}", 500)
