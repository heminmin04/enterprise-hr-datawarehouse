# GitHub 上传清单

> 目标：仓库看起来像一个"能跑、能讲、有文档"的完整项目，而不是一堆代码。

---

## 1 上传前检查（逐条打勾）

| 检查项 | 命令 / 操作 | 期望 |
|---|---|---|
| 没有密码进代码 | 搜索 `password` | 只有 `config.py` 的默认值和 `.env.example`，无真实密码 |
| `.env` 未提交 | `git status` 看不到 `.env` | 被 `.gitignore` 忽略 |
| `__pycache__` 未提交 | 同上 | 看不到 |
| `output/` 产物未提交 | 同上 | 看不到图表与报告（保留 .gitkeep） |
| 数据文件在 | `data/raw/` 下应有 CSV | 2 个文件，约 2MB |
| ECharts 本地文件在 | `frontend/static/js/echarts.min.js` | 约 1MB |
| 服务能启动 | `python backend/app.py` | 打开首页正常 |

---

## 2 建议的提交拆分（6 次，体现开发过程）

```bash
git init
git add .gitignore README.md requirements.txt
git commit -m "chore: 初始化项目结构与依赖说明"

git add database/ scripts/init_admin.py scripts/check_env.py
git commit -m "feat(db): 业务库与明细表设计，初始化脚本"

git add backend/ frontend/templates/login.html frontend/templates/register.html frontend/static/css/style.css frontend/static/js/common.js
git commit -m "feat(auth): 注册登录、会话与两级权限"

git add scripts/import_data.py data/raw/
git commit -m "feat(data): 真实数据集清洗与入库（10000 条）"

git add backend/services/dashboard_service.py backend/services/analysis_service.py backend/routes/dashboard.py backend/routes/analysis.py frontend/templates/dashboard.html frontend/templates/analysis.html frontend/static/js/dashboard.js frontend/static/js/analysis.js frontend/static/css/
git commit -m "feat(dashboard): 数据看板、多维交叉分析与 Excel 导出"

git add docs/ tests/ Dockerfile docker-compose.yml .env.example
git commit -m "docs: 需求/部署/测试/API 文档，补充 Docker 部署"
```

> 不要把全部文件一次性 `git add .` 提交。面试官看 commit 记录，能判断你是不是真的一个模块一个模块做出来的。

---

## 3 仓库设置

| 项 | 建议值 |
|---|---|
| 仓库名 | `smart-employment-platform` |
| Description | 基于 Flask + MySQL 的大学生就业数据分析平台，含两级权限、数据看板、多维分析与完整交付文档 |
| Topics | `flask` `mysql` `echarts` `data-analysis` `hive` `graduation-project` |
| 可见性 | Public（求职需要） |
| License | MIT |

---

## 4 README 必有的 5 个要素

1. 一句话说明项目是什么（第一行）
2. 能看到的截图（至少 3 张：登录、看板、分析页）
3. 快速开始（3 条命令内能跑起来）
4. 技术栈与架构图
5. 数据来源与已知限制（体现诚实，避免被追问翻车）

---

## 5 截图怎么拍

| 图 | 拍摄要点 |
|---|---|
| 登录页 | 完整窗口，不要露出浏览器书签栏 |
| 看板 | 全屏，确保 6 张图都在 |
| 多维分析 | 展示交叉表 + 合计列 |
| 下钻 | 点开某专业后的明细表格 |
| 数据管理 | 导入记录列表 |

命名建议：`docs/images/01-login.png`、`02-dashboard.png`…，README 里用相对路径引用。

---

## 6 常见翻车点

| 问题 | 后果 | 避免方式 |
|---|---|---|
| 把 `.env` 或真实密码传上去 | 安全隐患，面试减分 | `.gitignore` + 上传前搜索 |
| 只传代码不写 README | 别人不知道这是什么 | 先写 README |
| 声称数据是"真实企业数据" | 被追问即穿帮 | 如实写"天池公开问卷数据" |
| 声称"百万级数据" | 与代码不符 | 写"1 万条，万级样本" |
| 截图带个人信息 | 隐私风险 | 打码或换测试账号 |
| 一次性提交全部代码 | 看不出开发过程 | 按模块分 6 次提交 |
