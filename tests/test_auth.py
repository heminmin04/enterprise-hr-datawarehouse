# -*- coding: utf-8 -*-
"""
认证模块自测：不启动服务，直接用 Flask 测试客户端跑一遍全流程。
运行：python tests/test_auth.py
"""
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from backend.app import create_app

PASS, FAIL = "[PASS]", "[FAIL]"
results = []


def check(name, cond, extra=""):
    results.append(cond)
    print(f"{PASS if cond else FAIL} {name} {extra}")


def main():
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    r = c.get("/api/health")
    check("健康检查", r.status_code == 200 and r.get_json()["code"] == 0)

    r = c.get("/api/auth/colleges")
    check("学院列表", r.get_json()["code"] == 0 and len(r.get_json()["data"]) == 7,
          f"共 {len(r.get_json()['data'])} 个学院")

    r = c.get("/api/auth/me")
    check("未登录访问 /me 返回 401", r.get_json()["code"] == 401)

    r = c.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    check("错误密码被拒绝", r.get_json()["code"] == 400, r.get_json()["msg"])

    r = c.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    body = r.get_json()
    check("管理员登录成功", body["code"] == 0 and body["data"]["role"] == "admin")

    r = c.get("/api/auth/me")
    me = r.get_json()
    check("登录后可获取个人信息", me["code"] == 0 and me["data"]["username"] == "admin")

    r = c.post("/api/auth/logout")
    check("退出登录", r.get_json()["code"] == 0)
    r = c.get("/api/auth/me")
    check("退出后访问 /me 返回 401", r.get_json()["code"] == 401)

    import time
    uname = f"test_user_{int(time.time()) % 100000}"
    r = c.post("/api/auth/register", json={
        "username": uname, "password": "test123",
        "real_name": "测试用户", "role": "college", "college_id": 2,
    })
    check("注册学院账号", r.get_json()["code"] == 0, f"账号 {uname}")

    r = c.post("/api/auth/register", json={
        "username": uname, "password": "test123", "real_name": "重复", "role": "college", "college_id": 2,
    })
    check("重复用户名被拒绝", r.get_json()["code"] == 400, r.get_json()["msg"])

    r = c.post("/api/auth/register", json={"username": "ab", "password": "123", "role": "college"})
    check("非法参数被拒绝", r.get_json()["code"] == 400, r.get_json()["msg"])

    r = c.post("/api/auth/login", json={"username": uname, "password": "test123"})
    check("新注册账号可登录", r.get_json()["code"] == 0)

    total, passed = len(results), sum(1 for x in results if x)
    print("=" * 50)
    print(f"测试结果：{passed}/{total} 通过")
    return passed == total


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
