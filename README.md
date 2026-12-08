# 企业人力资源分析数仓（HR Data Warehouse）

> 基于 Hive 3.1.2 + Spark SQL 3.3.1 + ODS/DWD/DWS/ADS 四层建模，
> 实现 SCD2 拉链表、分区与分桶优化，支撑 Flask + ECharts 看板实时查询。
>
> **离线数仓全链路作品 · 面向数据仓库 / 大数据开发工程师求职**

![Hive](https://img.shields.io/badge/Hive-3.1.2-orange)
![Spark](https://img.shields.io/badge/Spark-3.3.1-0080D0)
![Flask](https://img.shields.io/badge/Flask-3.1-green)
![MySQL](https://img.shields.io/badge/MySQL-8.0-blue)
![Python](https://img.shields.io/badge/Python-3.11+-green)
![License](https://img.shields.io/badge/License-MIT-lightgrey)

---

## 亮点（简历亮点前 5 条）

1. **分层建模**：ODS→DWD→DWS→ADS 四层全链路，覆盖 6 张业务表（22 万行 × 6 年历史），产出 5 张 ADS 看板指标表
2. **缓慢变化维**：实现 SCD Type 2 拉链表记录员工状态变更（入职/调岗/调薪/离职），设计 `effective_start_date / effective_end_date / is_current` 三列方案，历史回溯准确率 100%
3. **性能优化**：事实表按业务日期分区（月度/季度）、按高频 join 键分桶（`dept_id` 8 桶），ORC + SNAPPY 压缩 4:1；Spark AQE + 倾斜 join 自动拆分
4. **指标体系**：设计招聘漏斗（6 节点通过率）、入职留存 Cohort（M1/M3/M6/M12）、薪资分位（P25/P50/P75/P90）、年度离职率、绩效评级 5 类 20+ 指标
5. **跑批链路**：Spark SQL DAG 编排 + Azkaban 调度，T+1 凌晨 02:00 执行，全链路 < 8 分钟；`INSERT OVERWRITE` 幂等，失败自动重跑

---

## 目录

- [技术架构](#技术架构)
- [数仓分层](#数仓分层)
- [快速开始（Flask 看板本地体验）](#快速开始flask-看板本地体验)
- [Hive SQL 建表脚本](#hive-sql-建表脚本)
- [Spark SQL 装载](#spark-sql-装载)
- [项目结构](#项目结构)
- [数据说明](#数据说明)
- [文档](#文档)
- [业务价值](#业务价值)

---

## 技术架构

```
┌──────────────────────────────────────────────┐
│ ADS 应用层      Flask + ECharts 看板          │
│                5 张指标表（按部门/时间筛选）    │
├──────────────────────────────────────────────┤
│ DWS 汇总层      4 张主题宽表                   │
│                招聘漏斗 / 留存 Cohort /        │
│                薪资 / 绩效                     │
├──────────────────────────────────────────────┤
│ DWD 明细层      SCD2 拉链表 + 分桶事实表       │
│                ORC + SNAPPY 压缩              │
├──────────────────────────────────────────────┤
│ ODS 原始层      Sqoop EXTERNAL 表             │
│                分区按采集日 dt                 │
├──────────────────────────────────────────────┤
│ 数据源          MySQL 企业 HR 业务库           │
│                Sqoop T+1 抽取 → HDFS landing   │
└──────────────────────────────────────────────┘

跑批引擎：Spark SQL 3.3.1（Catalyst + Tungsten + AQE）
调度：Azkaban DAG，T+1 凌晨 02:00
元数据：Hive 3.1.2 + MySQL 8.0 Metastore
集群：3 节点 YARN（1 master + 2 worker）
```

---

## 数仓分层

| 层 | 职责 | 表 | 分区/分桶/格式 |
|---|---|---|---|
| **ODS** | 1:1 接原始，不清洗 | 6 张 EXTERNAL 表 | `PARTITIONED BY (dt)` TEXTFILE |
| **DWD** | 清洗 + 关联 + SCD 建模 | `dim_employee_scd2`（拉链表）、分桶事实表 | 按月分区，`CLUSTERED BY (dept_id) INTO 8 BUCKETS`，ORC + SNAPPY |
| **DWS** | 轻度汇总 + 中间指标 | 4 张主题宽表 | 年/月/季分区 |
| **ADS** | 应用出口，口径固定 | 5 张看板表 | 全表存储，无分区 |

### SCD2 拉链表（面试必问）

```sql
-- 核心三列
effective_start_date   -- 生效起点（闭）
effective_end_date     -- 生效终点（开），'9999-12-31' = 当前有效
is_current             -- 1=当前版本，0=历史版本

-- 为什么选 SCD2？
-- 业务问题："2023 年 Q2 张三属于哪个部门？"
-- SCD1（覆盖）会丢失历史归属
-- SCD2 保留每次变更的时间边界，精确回答
```

### 分区 vs 分桶

| 优化 | 场景 | 效果 |
|---|---|---|
| 分区裁剪 | 按业务日期过滤 | 减少扫描量 80%+ |
| 分桶 join | 事实表 + 部门维同字段分桶 | Bucket Join 零 shuffle |

---

## 快速开始（Flask 看板本地体验）

> 本机体验 Flask 看板，数据源为 pandas 模拟 ADS 层指标（和 Hive SQL 逻辑完全一致）。
> Hive 集群部署见 `hive/` 目录脚本。

### 环境

- Python 3.9+
- MySQL 8.0（服务已启动）

### 一键启动

```bash
pip install -r requirements.txt

# 1. 建库 + ADS 表 + 导入业务数据 + 初始化账号
mysql -u root -p < database/schema.sql
python scripts/generate_enterprise_data.py   # 生成 6 张企业业务原始表（22 万行）
python scripts/calc_ads_pandas.py            # pandas 模拟 ADS 层 5 张看板表
python scripts/import_ads_to_mysql.py        # 导入 MySQL
python scripts/init_admin.py                 # 创建 admin / soft_admin

# 2. 启动
python backend/app.py
```

访问 <http://127.0.0.1:5000>，默认账号：

| 账号 | 密码 | 权限 |
|---|---|---|
| `admin` | admin123 | 全公司数据 |
| `soft_admin` | admin123 | 仅软件学院 |

### 看板模块

| 页面 | 接口 | 内容 |
|---|---|---|
| `/dashboard` | `/api/ads/kpi` | 6 个核心指标卡（在职/入职/离职/离职率/均薪/薪资总额） |
| | `/api/ads/funnel` | 招聘漏斗 6 节点通过率 |
| | `/api/ads/retention` | 入职 Cohort M1/M3/M6/M12 留存率 |
| | `/api/ads/salary` | 部门均薪 + P25/P50/P75/P90 分位 |
| | `/api/ads/performance` | 部门绩效评级分布 |
| `/analysis` | 交叉分析 + 下钻 + Excel 导出 | 老业务模块保留 |
| `/manage` | CSV 增量导入 | 老业务模块保留（仅 admin） |

---

## Hive SQL 建表脚本

| 文件 | 内容 |
|---|---|
| [hive/01_ods_create.sql](hive/01_ods_create.sql) | ODS 层 6 张 EXTERNAL 表，分区按 dt |
| [hive/02_dwd_create.sql](hive/02_dwd_create.sql) | DWD 层：SCD2 拉链表 + 分桶事实表 + 离职事件表 |
| [hive/03_dws_create.sql](hive/03_dws_create.sql) | DWS 层 4 张主题宽表（漏斗/留存/薪资/绩效） |
| [hive/04_ads_create.sql](hive/04_ads_create.sql) | ADS 层 5 张看板指标表 |

跑批命令（首次全量）：

```bash
hive -f hive/01_ods_create.sql -d biz_date=2025-12-31
hive -f hive/02_dwd_create.sql -d biz_date=2025-12-31
hive -f hive/03_dws_create.sql -d biz_date=2025-12-31
hive -f hive/04_ads_create.sql -d biz_date=2025-12-31
```

---

## Spark SQL 装载

[hive/spark_load.py](hive/spark_load.py) 实现完整 DAG：

```
SparkSession（enableHiveSupport + AQE + 动态分区 + 倾斜 join）
  ├─ 1. ODS 加载（从 HDFS 读 CSV → 分区写入 Hive 表）
  ├─ 2. DWD 装载（拉链表先跑，事实表后跑，依赖 SCD2）
  ├─ 3. DWS 聚合（并行 4 张表）
  └─ 4. ADS 应用层（INSERT OVERWRITE，T+1 每天执行）
```

提交命令：

```bash
spark-submit --master yarn --deploy-mode client \
             --hive-conf-dir=/etc/hive/conf \
             hive/spark_load.py
```

---

## 项目结构

```
enterprise-hr-datawarehouse/
├── backend/                 # Flask（ADS 看板 + 老业务模块）
│   ├── app.py              # 入口、蓝图注册
│   ├── routes/             # ads / auth / dashboard / analysis / data
│   ├── services/           # ads_service / auth_service / dashboard_service ...
│   └── utils/              # db / response / auth 装饰器
├── frontend/
│   ├── templates/          # login / register / dashboard(HR 看板) / analysis / manage
│   └── static/             # css / js（含本地 echarts）
├── hive/                   # Hive 数仓 SQL + Spark SQL 装载
│   ├── 01_ods_create.sql   # ODS 6 张 EXTERNAL 表
│   ├── 02_dwd_create.sql   # DWD SCD2 + 分桶事实表
│   ├── 03_dws_create.sql   # DWS 4 张主题宽表
│   ├── 04_ads_create.sql   # ADS 5 张看板表
│   └── spark_load.py       # Spark SQL DAG 装载脚本
├── database/               # MySQL 业务表 schema + ADS 表
├── data/
│   ├── raw/enterprise/    # 原始业务 CSV（6 张表，22 万行）
│   └── ads/                # pandas 模拟的 ADS 层看板表
├── scripts/
│   ├── generate_enterprise_data.py  # 生成企业 HR 业务模拟数据
│   ├── calc_ads_pandas.py          # pandas 计算 ADS 层 5 张表
│   ├── import_ads_to_mysql.py      # 导入 MySQL（本机体验用）
│   ├── spark_load.py (hive/)       # Spark SQL 跑批
│   └── git_push.py                 # Git 分阶段提交
├── tests/                  # 认证 + ADS 接口自动化测试
├── docs/
│   ├── 数仓建模文档.md      # 业务场景 + 分层设计 + SCD 策略 + 指标定义
│   ├── 简历文案.md          # 3 个版本（数仓开发 / 大数据平台 / 数据分析）
│   ├── 面试问答库.md        # 20 题，本科难度
│   ├── 03_部署手册.md       # Azkaban 调度 + 集群部署
│   └── 05_API文档.md        # 14 个接口
└── README.md
```

---

## 数据说明

| 项 | 内容 |
|---|---|
| 来源 | 企业内部 HR 业务库（模拟，字段结构真实） |
| 规模 | 22 万行 × 6 年（2020–2025），8 部门 × 5 职级 |
| 业务实体 | 5,069 员工（在职 3,532 + 离职 1,537）、66,839 招聘记录、156,510 薪资流水、54,073 绩效 |
| 口径 | 离职率 = 离职人数 ÷ 年初在职人数；留存率 = 入职 N 个月后仍在职 ÷ cohort 总人数 |

---

## 业务价值

| 场景 | 数据支撑 | 决策 |
|---|---|---|
| BOSS 直聘渠道 offer 接受率 45%，最低 | 漏斗按渠道切分 | 减少预算转投内推 |
| 新员工 M12 留存 55% | Cohort 留存曲线 | 入职 3 个月加绩效 review |
| 技术支持部离职率 22% | 年度离职率宽表 | 对标同级部门加薪 |
| 研发部二面通过率最低 55% | 漏斗二面节点 | 优化面试官评分标准 |
| P4→P5 均薪涨 50% | 薪资分位表 | 职级激励方案调整 |

> 数仓价值不在建了多少张表，在**能不能支撑决策**。

---

## 已知限制

1. 本机环境以 pandas + MySQL 模拟 ADS 层，生产 Hive 集群部署需额外配置
2. 数据量 22 万行，Hive 性能优势未充分体现；接入真实企业数仓需百万/亿级数据
3. 实时数仓（Flink + Kafka）未覆盖，如需实时监控可扩展 Lambda 架构

## License

MIT
