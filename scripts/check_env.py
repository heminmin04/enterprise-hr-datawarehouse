# -*- coding: utf-8 -*-
"""
环境自检脚本：确认“能不能开始跑项目”。
用法：python scripts/check_env.py
输出：Python 版本、依赖是否齐全、目录是否正常、MySQL 是否可连
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE_DIR = Path(__file__).resolve().parent.parent
OK, FAIL = "[OK]  ", "[FAIL]"


def check_python():
    print(f"{OK} Python 版本：{sys.version.split()[0]}")
    if sys.version_info < (3, 9):
        print(f"{FAIL} 建议 Python 3.9 以上")


def check_packages():
    required = ["flask", "pymysql", "pandas", "numpy", "openpyxl", "pyecharts"]
    missing = []
    for name in required:
        try:
            __import__(name)
            print(f"{OK} 依赖 {name} 已安装")
        except ImportError:
            missing.append(name)
            print(f"{FAIL} 依赖 {name} 未安装")
    if missing:
        print("\n修复命令：")
        print(f"  python -m pip install {' '.join(missing)}")
        print("  或：python -m pip install -r requirements.txt")
    return not missing


def check_dirs():
    dirs = ["data/raw", "data/cleaned", "database", "backend", "frontend/templates"]
    for d in dirs:
        p = BASE_DIR / d
        print(f"{OK if p.exists() else FAIL} 目录 {d} {'存在' if p.exists() else '缺失'}")


def check_data_files():
    raw = BASE_DIR / "data" / "raw"
    csvs = list(raw.glob("*.csv")) if raw.exists() else []
    if csvs:
        for f in csvs:
            print(f"{OK} 原始数据：{f.name}（{round(f.stat().st_size / 1024, 1)} KB）")
    else:
        print(f"{FAIL} data/raw 下还没有 CSV，请把天池下载的文件放进去")


def check_mysql():
    try:
        import pymysql
        from backend.config import Config
    except ImportError as e:
        print(f"{FAIL} 无法导入配置：{e}")
        return
    cfg = Config.MYSQL
    try:
        conn = pymysql.connect(
            host=cfg["host"], port=cfg["port"], user=cfg["user"],
            password=cfg["password"], charset=cfg["charset"], connect_timeout=3,
        )
        with conn.cursor() as cur:
            cur.execute("SHOW DATABASES LIKE %s", (cfg["database"],))
            exists = cur.fetchone()
        conn.close()
        if exists:
            print(f"{OK} MySQL 连接成功，库 {cfg['database']} 已存在")
        else:
            print(f"{OK} MySQL 连接成功，但库 {cfg['database']} 未创建")
            print("     执行：mysql -u root -p < database/schema.sql")
    except Exception as e:
        print(f"{FAIL} MySQL 连接失败：{e}")
        print("     检查：MySQL 服务是否启动（services.msc）、账号密码是否正确（backend/config.py）")


if __name__ == "__main__":
    print("=" * 50)
    print("智就业平台 · 环境自检")
    print("=" * 50)
    check_python()
    check_packages()
    check_dirs()
    check_data_files()
    check_mysql()
    print("=" * 50)
    print("自检结束")
