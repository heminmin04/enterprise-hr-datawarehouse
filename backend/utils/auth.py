# -*- coding: utf-8 -*-
"""权限装饰器：接口第一道闸门"""
from functools import wraps
from flask import session, request

from backend.utils.response import fail


def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return fail("未登录或登录已过期", 401)
        return func(*args, **kwargs)
    return wrapper


def role_required(*roles):
    """限定角色才可访问，如 @role_required('admin')"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                return fail("未登录或登录已过期", 401)
            if session.get("role") not in roles:
                return fail("无权限访问该功能", 403)
            return func(*args, **kwargs)
        return wrapper
    return decorator


def current_user():
    return {
        "id": session.get("user_id"),
        "username": session.get("username"),
        "role": session.get("role"),
        "college_id": session.get("college_id"),
    }


def client_ip():
    return request.headers.get("X-Forwarded-For", request.remote_addr)
