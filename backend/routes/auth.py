# -*- coding: utf-8 -*-
"""认证路由：注册 / 登录 / 退出 / 当前用户 / 学院列表"""
from flask import Blueprint, request, session

from backend.services import auth_service
from backend.services.auth_service import AuthError
from backend.utils.auth import login_required, client_ip
from backend.utils.db import query_all
from backend.utils.response import ok, fail

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
def register():
    body = request.get_json(silent=True) or {}
    try:
        data = auth_service.register(
            username=body.get("username"),
            password=body.get("password"),
            real_name=body.get("real_name"),
            role=body.get("role", "college"),
            college_id=body.get("college_id"),
        )
        return ok(data, "注册成功")
    except AuthError as e:
        return fail(str(e))
    except Exception as e:
        return fail(f"注册失败：{e}", 500)


@auth_bp.post("/login")
def login():
    body = request.get_json(silent=True) or request.form
    try:
        user = auth_service.login(
            username=body.get("username"),
            password=body.get("password"),
            ip=client_ip(),
            ua=request.headers.get("User-Agent", ""),
        )
        # 会话里只放必要信息，不放密码
        session.clear()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["role"] = user["role"]
        session["college_id"] = user["college_id"]
        session.permanent = True
        return ok(user, "登录成功")
    except AuthError as e:
        return fail(str(e))
    except Exception as e:
        return fail(f"登录失败：{e}", 500)


@auth_bp.post("/logout")
def logout():
    session.clear()
    return ok(None, "已退出登录")


@auth_bp.get("/me")
@login_required
def me():
    profile = auth_service.get_profile(session["user_id"])
    return ok(profile)


@auth_bp.get("/colleges")
def colleges():
    """注册页下拉框用，不需要登录"""
    rows = query_all("SELECT id, college_code, college_name FROM sys_college WHERE status = 1 ORDER BY id")
    return ok(rows)
