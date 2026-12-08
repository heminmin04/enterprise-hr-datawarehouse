-- ============================================================
-- 实时数仓（Lambda 架构）DDL —— Flink + Kafka + HBase
-- 离线层：Hive（同 01~04 的离线链路，T+1）
-- 实时层：Flink CDC 消费 MySQL binlog → Kafka → Flink KeyedStream 聚合 → HBase
-- 服务层：Flask 看板查询 HBase（实时） + Hive（离线），结果按时间窗口合并
-- ============================================================
-- 技术选型（本科难度，面试能讲清）：
--   CDC       : Flink CDC 3.x 监听 hr_employee / hr_recruit / hr_salary binlog
--   消息队列  : Kafka 3.x，topic 按表拆分（hr_employee_cdc / hr_recruit_cdc / hr_salary_cdc）
--   计算引擎  : Flink 1.18，SQL API + DataStream API 混合
--   实时存储  : HBase 2.x，rowkey = 业务主键 + 窗口前缀
--   服务层合并: Flink SQL 的 UNION ALL 把离线快照和实时增量合并成最终视图
-- ============================================================

-- ------------------------------------------------------------
-- 第 1 步：MySQL 源端开启 binlog（企业业务库，假设叫 hr_business）
-- ------------------------------------------------------------
-- my.cnf 必须配置：
--   server-id = 1
--   log_bin = mysql-bin
--   binlog_format = ROW
--   gtid_mode = ON
--   enforce_gtid_consistency = ON
-- Flink CDC 连接时会自动识别 GTID，支持断点续传

-- ------------------------------------------------------------
-- 第 2 步：Kafka topic 创建（3 个，1 个业务 1 个）
-- ------------------------------------------------------------
-- kafka-topics.sh --create --topic hr_employee_cdc     --partitions 4 --replication-factor 1
-- kafka-topics.sh --create --topic hr_recruit_cdc      --partitions 4 --replication-factor 1
-- kafka-topics.sh --create --topic hr_salary_cdc       --partitions 4 --replication-factor 1

-- ------------------------------------------------------------
-- 第 3 步：Flink CDC 建表（Flink SQL DDL，连 MySQL 源）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS flink_employee_src (
    employee_id     STRING,
    name            STRING,
    department_id   STRING,
    job_level       STRING,
    hire_date       STRING,
    leave_date      STRING,
    status          STRING,           -- active / resigned
    salary_monthly  DECIMAL(10,2),
    update_time     TIMESTAMP(0) METADATA FROM 'timestamp',
    PRIMARY KEY (employee_id) NOT ENFORCED
) WITH (
    'connector'  = 'mysql-cdc',
    'hostname'   = '127.0.0.1',
    'port'       = '3306',
    'database-name' = 'hr_business',
    'table-name' = 'hr_employee',
    'username'   = 'flink_cdc',
    'password'   = '***',
    'scan.startup.mode' = 'initial',   -- 先读全量快照，再追增量
    'scan.incremental.snapshot.enabled' = 'true'
);

CREATE TABLE IF NOT EXISTS flink_recruit_src (
    recruit_id      STRING,
    employee_id     STRING,
    job_title       STRING,
    interview_round INT,
    result          STRING,            -- passed / rejected / offer
    apply_time      STRING,
    hire_time       STRING,
    PRIMARY KEY (recruit_id) NOT ENFORCED
) WITH (
    'connector'  = 'mysql-cdc',
    'hostname'   = '127.0.0.1',
    'port'       = '3306',
    'database-name' = 'hr_business',
    'table-name' = 'hr_recruit',
    'username'   = 'flink_cdc',
    'password'   = '***',
    'scan.startup.mode' = 'initial'
);

CREATE TABLE IF NOT EXISTS flink_salary_src (
    salary_id       STRING,
    employee_id     STRING,
    salary_month    STRING,
    base_salary     DECIMAL(10,2),
    bonus           DECIMAL(10,2),
    total_salary    DECIMAL(10,2),
    PRIMARY KEY (salary_id) NOT ENFORCED
) WITH (
    'connector'  = 'mysql-cdc',
    'hostname'   = '127.0.0.1',
    'port'       = '3306',
    'database-name' = 'hr_business',
    'table-name' = 'hr_salary',
    'username'   = 'flink_cdc',
    'password'   = '***',
    'scan.startup.mode' = 'initial'
);

-- ------------------------------------------------------------
-- 第 4 步：Flink 实时聚合（SQL API）
--   核心指标：实时在职人数、实时招聘漏斗、实时薪资总额
--   窗口选择：滚动窗口 TUMBLE(size = 1 minute)，企业看板 1 分钟刷新够用
-- ------------------------------------------------------------

-- 4.1 实时在职人数（按部门，1 分钟窗口）
CREATE TABLE IF NOT EXISTS rt_employee_count_by_dept (
    department_id   STRING,
    active_count    BIGINT,
    window_start    TIMESTAMP(0),
    window_end      TIMESTAMP(0),
    PRIMARY KEY (department_id, window_start) NOT ENFORCED
) WITH (
    'connector' = 'hbase',
    'table-name' = 'rt_employee_count',
    'zookeeper.quorum' = '127.0.0.1:2181',
    'column-family' = 'info',
    'row-key' = 'department_id + "_" + DATE_FORMAT(window_start, "yyyyMMddHHmm")'
);

INSERT INTO rt_employee_count_by_dept
SELECT
    department_id,
    COUNT(*)                         AS active_count,
    TUMBLE_START(update_time, INTERVAL '1' MINUTE) AS window_start,
    TUMBLE_END(update_time,   INTERVAL '1' MINUTE) AS window_end
FROM flink_employee_src
WHERE status = 'active'
GROUP BY department_id,
         TUMBLE(update_time, INTERVAL '1' MINUTE);

-- 4.2 实时招聘漏斗（按季度，10 分钟窗口）
CREATE TABLE IF NOT EXISTS rt_recruit_funnel (
    quarter         STRING,
    apply_count     BIGINT,
    interview_count BIGINT,
    offer_count     BIGINT,
    hire_count      BIGINT,
    window_start    TIMESTAMP(0),
    PRIMARY KEY (quarter, window_start) NOT ENFORCED
) WITH (
    'connector' = 'hbase',
    'table-name' = 'rt_recruit_funnel',
    'zookeeper.quorum' = '127.0.0.1:2181',
    'column-family' = 'info',
    'row-key' = 'quarter + "_" + DATE_FORMAT(window_start, "yyyyMMddHHmm")'
);

INSERT INTO rt_recruit_funnel
SELECT
    CONCAT(YEAR(TO_TIMESTAMP(apply_time, 'yyyy-MM-dd')), 'Q',
           CAST(CEIL(QUARTER(TO_TIMESTAMP(apply_time, 'yyyy-MM-dd'))) AS STRING)) AS quarter,
    COUNT(*)                                                                       AS apply_count,
    COUNT(CASE WHEN interview_round >= 1 THEN 1 END)                              AS interview_count,
    COUNT(CASE WHEN result = 'offer'     THEN 1 END)                              AS offer_count,
    COUNT(CASE WHEN result = 'passed'    THEN 1 END)                              AS hire_count,
    TUMBLE_START(TO_TIMESTAMP(apply_time, 'yyyy-MM-dd'), INTERVAL '10' MINUTE)    AS window_start
FROM flink_recruit_src
GROUP BY
    CONCAT(YEAR(TO_TIMESTAMP(apply_time, 'yyyy-MM-dd')), 'Q',
           CAST(CEIL(QUARTER(TO_TIMESTAMP(apply_time, 'yyyy-MM-dd'))) AS STRING)),
    TUMBLE(TO_TIMESTAMP(apply_time, 'yyyy-MM-dd'), INTERVAL '10' MINUTE);

-- 4.3 实时薪资总额（全公司，1 分钟窗口）
CREATE TABLE IF NOT EXISTS rt_salary_total (
    salary_month    STRING,
    total_amount    DECIMAL(12,2),
    employee_count  BIGINT,
    window_start    TIMESTAMP(0),
    PRIMARY KEY (salary_month, window_start) NOT ENFORCED
) WITH (
    'connector' = 'hbase',
    'table-name' = 'rt_salary_total',
    'zookeeper.quorum' = '127.0.0.1:2181',
    'column-family' = 'info',
    'row-key' = 'salary_month + "_" + DATE_FORMAT(window_start, "yyyyMMddHHmm")'
);

INSERT INTO rt_salary_total
SELECT
    salary_month,
    SUM(total_salary) AS total_amount,
    COUNT(*)          AS employee_count,
    TUMBLE_START(PROCTIME(), INTERVAL '1' MINUTE) AS window_start
FROM flink_salary_src
GROUP BY salary_month, TUMBLE(PROCTIME(), INTERVAL '1' MINUTE);

-- ------------------------------------------------------------
-- 第 5 步：Flink SQL 服务层视图（离线 + 实时合并）
--   把 Hive ADS 的 T+1 快照和 HBase 的实时增量 UNION ALL
--   Flask 看板直接查这个视图，无需关心离线/实时边界
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_employee_count_merged AS
SELECT department_id, active_count, dt AS stat_date, 'offline' AS source
FROM hive_ads.dws_employee_count            -- Hive 离线表（T+1）
UNION ALL
SELECT department_id, active_count,
       DATE_FORMAT(window_start, 'yyyy-MM-dd') AS stat_date,
       'realtime' AS source
FROM rt_employee_count_by_dept;

-- Flask 看板查询示例（按 stat_date 取最新一条，优先 realtime）：
-- SELECT department_id, active_count FROM (
--   SELECT *, ROW_NUMBER() OVER (PARTITION BY department_id ORDER BY stat_date DESC, source DESC) AS rn
--   FROM v_employee_count_merged
-- ) WHERE rn = 1;

-- ------------------------------------------------------------
-- 第 6 步：Flink 任务启动命令（供面试讲）
-- ------------------------------------------------------------
-- flink run -d \
--   -c com.enterprisehr.RtWarehouseJob \
--   /opt/flink/lib/enterprise-hr-rt-warehouse.jar \
--   --mysql-host 127.0.0.1 \
--   --kafka-bootstrap 127.0.0.1:9092 \
--   --hbase-zookeeper 127.0.0.1:2181
