# -*- coding: utf-8 -*-
"""认证服务：注册、登录、日志写入都放这里，路由只负责收参数"""
import re
from werkzeug.security import generate_password_hash, check_password_hash

from backend.utils.db import query_one, execute

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{4,20}$")
VALID_ROLES = ("admin", "college")


class AuthError(Exception):
    """业务异常：路由捕获后转成统一 JSON"""


def _write_login_log(user_id, username, ip, ua, status, msg):
    execute(
        "INSERT INTO sys_login_log (user_id, username, login_ip, user_agent, status, msg) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (user_id, username, (ip or "")[:64], (ua or "")[:255], status, (msg or "")[:200]),
    )


def _write_op_log(user_id, username, module, action, detail, ip):
    execute(
        "INSERT INTO sys_operation_log (user_id, username, module, action, detail, ip) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (user_id, username, module, action, (detail or "")[:500], (ip or "")[:64]),
    )


def register(username, password, real_name, role, college_id):
    """注册：参数校验 → 查重 → 加密 → 入库"""
    username = (username or "").strip()
    real_name = (real_name or "").strip()

    if not USERNAME_RE.match(username):
        raise AuthError("用户名需为 4-20 位字母、数字或下划线")
    if not password or len(password) < 6:
        raise AuthError("密码至少 6 位")
    if role not in VALID_ROLES:
        raise AuthError("角色不合法")
    if role == "college" and not college_id:
        raise AuthError("学院用户必须选择所属学院")

    if query_one("SELECT id FROM sys_user WHERE username = %s", (username,)):
        raise AuthError("用户名已存在")

    if role == "admin":
        college_id = None

    user_id = execute(
        "INSERT INTO sys_user (username, password_hash, real_name, role, college_id) "
        "VALUES (%s, %s, %s, %s, %s)",
        (username, generate_password_hash(password), real_name, role, college_id),
    )
    return {"id": user_id, "username": username, "real_name": real_name, "role": role}


def login(username, password, ip="", ua=""):
    """登录：校验账号密码与状态，成功写登录日志并刷新最后登录时间"""
    username = (username or "").strip()
    if not username or not password:
        raise AuthError("请输入用户名和密码")

    user = query_one(
        "SELECT id, username, password_hash, real_name, role, college_id, status "
        "FROM sys_user WHERE username = %s",
        (username,),
    )

    if not user:
        _write_login_log(None, username, ip, ua, 0, "用户不存在")
        raise AuthError("用户名或密码错误")

    if user["status"] != 1:
        _write_login_log(user["id"], username, ip, ua, 0, "账号已禁用")
        raise AuthError("账号已被禁用，请联系管理员")

    if not check_password_hash(user["password_hash"], password):
        _write_login_log(user["id"], username, ip, ua, 0, "密码错误")
        raise AuthError("用户名或密码错误")

    execute("UPDATE sys_user SET last_login_at = NOW() WHERE id = %s", (user["id"],))
    _write_login_log(user["id"], username, ip, ua, 1, "登录成功")
    _write_op_log(user["id"], username, "auth", "login", "登录系统", ip)

    return {
        "id": user["id"],
        "username": user["username"],
        "real_name": user["real_name"],
        "role": user["role"],
        "college_id": user["college_id"],
    }


def get_profile(user_id):
    return query_one(
        "SELECT u.id, u.username, u.real_name, u.role, u.college_id, c.college_name "
        "FROM sys_user u LEFT JOIN sys_college c ON u.college_id = c.id WHERE u.id = %s",
        (user_id,),
    )
