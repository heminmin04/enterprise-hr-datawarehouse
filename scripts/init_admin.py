# -*- coding: utf-8 -*-
"""
初始化账号：创建 1 个校级管理员 + 1 个学院账号。
用法：python scripts/init_admin.py
默认密码 admin123（首次登录后请自行修改）
"""
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from backend.utils.db import query_one, execute
from werkzeug.security import generate_password_hash


def ensure_user(username, password, real_name, role, college_code=None):
    if query_one("SELECT id FROM sys_user WHERE username = %s", (username,)):
        print(f"跳过（已存在）：{username}")
        return
    college_id = None
    if college_code:
        row = query_one("SELECT id FROM sys_college WHERE college_code = %s", (college_code,))
        college_id = row["id"] if row else None
    execute(
        "INSERT INTO sys_user (username, password_hash, real_name, role, college_id) "
        "VALUES (%s, %s, %s, %s, %s)",
        (username, generate_password_hash(password), real_name, role, college_id),
    )
    print(f"创建成功：{username} / {password}（{role}）")


if __name__ == "__main__":
    ensure_user("admin", "admin123", "校级管理员", "admin")
    ensure_user("soft_admin", "admin123", "软件学院负责人", "college", "SOFT")
    print("完成。现在可以启动：python backend/app.py")
