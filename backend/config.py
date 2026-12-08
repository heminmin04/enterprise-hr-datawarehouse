# -*- coding: utf-8 -*-
"""
全局配置：所有路径、数据库账号都从这里取。
好处：换电脑部署时只改一个文件（或用环境变量覆盖），不用到处找代码改。
"""
import os
from pathlib import Path

# 项目根目录：backend/config.py 往上两级
BASE_DIR = Path(__file__).resolve().parent.parent

# 数据目录
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"          # 天池下载的原始 CSV 放这里
CLEANED_DIR = DATA_DIR / "cleaned"  # 清洗后的 CSV
OUTPUT_DIR = BASE_DIR / "output"
CHART_DIR = OUTPUT_DIR / "charts"   # pyecharts 生成的图表
REPORT_DIR = OUTPUT_DIR / "reports" # 分析报告


class Config:
    # Flask 会话密钥（部署到服务器时一定要改）
    SECRET_KEY = os.getenv("SECRET_KEY", "smart-employment-dev-key-2026")
    JSON_AS_ASCII = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # MySQL 业务库
    MYSQL = {
        "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQL_PORT", 3306)),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", "root"),
        "database": os.getenv("MYSQL_DATABASE", "smart_employment"),
        "charset": "utf8mb4",
    }

    # 上传限制
    MAX_CONTENT_LENGTH = 20 * 1024 * 1024  # 20MB

    # 数据字典：岗位需求侧 / 毕业生供给侧
    DATA_TYPES = {
        "graduate": "毕业生就业问卷",
        "job": "招聘岗位",
    }


def ensure_dirs():
    """确保运行所需目录都存在（首次启动调用）"""
    for d in (RAW_DIR, CLEANED_DIR, CHART_DIR, REPORT_DIR):
        d.mkdir(parents=True, exist_ok=True)
