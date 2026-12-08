# -*- coding: utf-8 -*-
"""应用入口：python backend/app.py 启动"""
import os
import sys
from datetime import timedelta
from pathlib import Path

from flask import Flask, redirect, render_template, session

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from backend.config import Config, ensure_dirs
from backend.routes.auth import auth_bp
from backend.routes.dashboard import dashboard_bp
from backend.routes.analysis import analysis_bp
from backend.routes.data import data_bp
from backend.routes.ads import ads_bp
from backend.utils.response import fail


def create_app():
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "frontend" / "templates"),
        static_folder=str(BASE_DIR / "frontend" / "static"),
    )
    app.config.from_object(Config)
    app.permanent_session_lifetime = timedelta(hours=8)
    ensure_dirs()

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(data_bp)
    app.register_blueprint(ads_bp)

    @app.get("/")
    def index():
        # 已登录进看板，未登录去登录页（页面在阶段 4 补，先占位）
        return redirect("/dashboard" if session.get("user_id") else "/login")

    @app.get("/login")
    def login_page():
        if session.get("user_id"):
            return redirect("/dashboard")
        return render_template("login.html")

    @app.get("/register")
    def register_page():
        return render_template("register.html")

    @app.get("/analysis")
    def analysis_page():
        if not session.get("user_id"):
            return redirect("/login")
        return render_template("analysis.html")

    @app.get("/manage")
    def manage_page():
        if not session.get("user_id"):
            return redirect("/login")
        return render_template("manage.html")

    @app.get("/dashboard")
    def dashboard_page():
        if not session.get("user_id"):
            return redirect("/login")
        return render_template("dashboard.html")

    @app.get("/api/health")
    def health():
        return {"code": 0, "msg": "ok", "data": {"service": "smart-employment", "status": "running"}}

    @app.errorhandler(404)
    def not_found(_):
        return fail("接口不存在", 404)

    @app.errorhandler(500)
    def server_error(e):
        return fail(f"服务器内部错误：{e}", 500)

    return app


app = create_app()

if __name__ == "__main__":
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "5000"))
    print("=" * 50)
    print(f"智就业平台已启动：http://{host}:{port}")
    print(f"健康检查：http://{host}:{port}/api/health")
    print("=" * 50)
    app.run(host=host, port=port, debug=True)
