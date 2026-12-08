# -*- coding: utf-8 -*-
"""
分 6 次提交，体现项目演进过程。
用法：python scripts/git_push.py              # 只初始化 + 提交
      python scripts/git_push.py --remote https://github.com/xxx/smart-employment-platform.git
                                              # 顺带 push
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def run(cmd):
    """在 ROOT 目录下执行命令并打印"""
    print(f"$ {cmd}")
    r = subprocess.run(cmd, cwd=ROOT, shell=True, text=True, capture_output=True)
    if r.stdout.strip(): print(r.stdout.strip())
    if r.stderr.strip() and "warning" not in r.stderr.lower():
        print("[warn]", r.stderr.strip())
    return r.returncode == 0


def commit(msg, files):
    run(f'git add {" ".join(files)}')
    if run('git status --porcelain'):
        run(f'git commit -m "{msg}"')


def main():
    if not run("git rev-parse --is-inside-work-tree 2>&1"):
        run("git init")

    # ---------- 1. 基础结构 ----------
    commit(
        "chore: init project structure & dependencies",
        [".gitignore", "README.md", "requirements.txt", "Dockerfile", "docker-compose.yml", ".env.example"],
    )

    # ---------- 2. 数据库与初始化脚本 ----------
    commit(
        "feat(db): schema + detail tables + init scripts",
        ["database/", "scripts/init_admin.py", "scripts/check_env.py"],
    )

    # ---------- 3. 认证模块 ----------
    commit(
        "feat(auth): register login logout with session & role guards",
        [
            "backend/app.py", "backend/config.py",
            "backend/__init__.py", "backend/routes/__init__.py", "backend/services/__init__.py",
            "backend/utils/__init__.py", "backend/models/__init__.py",
            "backend/routes/auth.py", "backend/services/auth_service.py",
            "backend/utils/db.py", "backend/utils/response.py", "backend/utils/auth.py",
            "frontend/templates/login.html", "frontend/templates/register.html",
            "frontend/static/css/style.css", "frontend/static/js/common.js",
        ],
    )

    # ---------- 4. 数据导入 ----------
    commit(
        "feat(data): real dataset cleaning + import pipeline",
        ["scripts/import_data.py", "data/raw/"],
    )

    # ---------- 5. 看板 + 分析 + 数据管理 ----------
    commit(
        "feat(dashboard): kpi + 6 charts, cross analysis, drill-down, excel export, csv upload",
        [
            "backend/routes/dashboard.py", "backend/routes/analysis.py", "backend/routes/data.py",
            "backend/services/dashboard_service.py", "backend/services/analysis_service.py", "backend/services/data_service.py",
            "frontend/static/js/echarts.min.js",
            "frontend/static/css/dashboard.css", "frontend/static/css/analysis.css",
            "frontend/static/js/dashboard.js", "frontend/static/js/analysis.js", "frontend/static/js/manage.js",
            "frontend/templates/dashboard.html", "frontend/templates/analysis.html", "frontend/templates/manage.html",
        ],
    )

    # ---------- 6. 测试与文档 ----------
    commit(
        "docs: requirement, deployment, test cases, api doc, weekly report, github checklist",
        ["tests/", "docs/"],
    )

    # ---------- 统计 ----------
    r = subprocess.run("git log --oneline", cwd=ROOT, shell=True, text=True, capture_output=True)
    print("\n提交历史：")
    print(r.stdout)
    r2 = subprocess.run("git status --porcelain", cwd=ROOT, shell=True, text=True, capture_output=True)
    if r2.stdout.strip():
        print("未提交：")
        print(r2.stdout)
    else:
        print("工作区干净 ✓")

    # ---------- push ----------
    if len(sys.argv) >= 2 and sys.argv[1].startswith("http"):
        url = sys.argv[1]
        run(f"git branch -M main")
        run(f"git remote add origin {url} 2>&1 || git remote set-url origin {url}")
        run(f"git push -u origin main")


if __name__ == "__main__":
    main()
