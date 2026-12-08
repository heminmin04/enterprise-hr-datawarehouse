# -*- coding: utf-8 -*-
"""
ADS 看板路由 —— 给 Flask 前端看板提供数据接口。
所有接口只查 ads_board_* 表（ADS 应用层），不直接碰 ODS/DWD/DWS。
"""
from flask import Blueprint, request

from ..utils.auth import login_required, role_required
from ..utils.response import ok, fail
from ..services.ads_service import (
    get_kpi, get_funnel, get_retention, get_salary_stat, get_perf_stat,
    get_kpi_years, get_funnel_quarters,
)

ads_bp = Blueprint("ads", __name__, url_prefix="/api/ads")


def _get_dept_id():
    """从会话里取当前用户的部门 id，学院角色必须锁本院。"""
    from flask import session
    role = session.get("role")
    dept_id = session.get("dept_id")
    if role == "college" and dept_id:
        return int(dept_id)
    # 校级管理员可以通过 ?dept_id=xxx 指定，不传则查全公司（0）
    q = request.args.get("dept_id")
    if q:
        return int(q)
    return 0


@ads_bp.route("/kpi")
@login_required
def kpi():
    year = request.args.get("year", 2025, type=int)
    return ok(get_kpi(year=year, dept_id=_get_dept_id()))


@ads_bp.route("/funnel")
@login_required
def funnel():
    quarter = request.args.get("quarter")
    return ok(get_funnel(quarter=quarter, dept_id=_get_dept_id()))


@ads_bp.route("/retention")
@login_required
def retention():
    return ok(get_retention(dept_id=_get_dept_id()))


@ads_bp.route("/salary")
@login_required
def salary():
    year = request.args.get("year", 2025, type=int)
    return ok(get_salary_stat(year=year))


@ads_bp.route("/performance")
@login_required
def performance():
    year = request.args.get("year", 2025, type=int)
    return ok(get_perf_stat(year=year))


@ads_bp.route("/filters")
@login_required
def filters():
    return ok({
        "years": get_kpi_years(),
        "quarters": get_funnel_quarters(),
    })
