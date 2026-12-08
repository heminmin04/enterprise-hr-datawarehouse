# -*- coding: utf-8 -*-
"""看板接口：统一入口，权限在服务端强制生效"""
from flask import Blueprint, request, session

from backend.services import dashboard_service
from backend.utils.auth import login_required
from backend.utils.response import ok, fail

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


def _args():
    """取过滤参数；学院角色强制锁定本院，忽略前端传值"""
    if session.get("role") == "college":
        college_id = session.get("college_id")
    else:
        raw = request.args.get("college_id")
        college_id = int(raw) if raw and raw.isdigit() else None

    major = request.args.get("major") or None
    education = request.args.get("education") or None
    return college_id, major, education


@dashboard_bp.get("/filters")
@login_required
def filters():
    data = dashboard_service.get_filters()
    # 学院用户只能看到自己
    if session.get("role") == "college":
        data["colleges"] = [c for c in data["colleges"] if c["id"] == session.get("college_id")]
    return ok(data)


@dashboard_bp.get("/overview")
@login_required
def overview():
    try:
        college_id, major, education = _args()
        data = dashboard_service.build_overview(college_id, major, education)
        return ok(data)
    except Exception as e:
        return fail(f"看板数据加载失败：{e}", 500)
