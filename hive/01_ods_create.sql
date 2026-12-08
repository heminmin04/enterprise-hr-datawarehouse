-- =====================================================================
-- ODS 层（Operational Data Store）
-- 作用：原始数据接入层，1:1 映射 MySQL 业务表，不做清洗，保留原始结构
-- 来源：通过 Sqoop 从企业 MySQL 库导出到 HDFS，LOAD 进 Hive 外部表
-- 分区策略：按 dt（采集批次日期）分区，支持增量装载
-- =====================================================================

CREATE DATABASE IF NOT EXISTS hr_dw
  COMMENT '企业人力资源数仓'
  WITH DBPROPERTIES ('creator' = 'datalab', 'create_date' = '2025-01-01');
USE hr_dw;

-- -------------------- 1. 部门表（稳定维度） --------------------
-- Sqoop 命令参考：
-- sqoop import --connect jdbc:mysql://db-host:3306/hr
--              --username xxx --password xxx
--              --table hr_department
--              --as-textfile --fields-terminated-by ','
--              --target-dir /user/hive/warehouse/hr_dw/ods_department/dt=2025-12-31
CREATE EXTERNAL TABLE IF NOT EXISTS ods_department (
  dept_id     INT         COMMENT '部门ID',
  dept_name   STRING      COMMENT '部门名称',
  dept_type   STRING      COMMENT '部门类型（技术/产品/运营/市场/职能）',
  city        STRING      COMMENT '所在城市'
)
PARTITIONED BY (dt STRING COMMENT '采集批次日期')
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/hr_dw/ods_department'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- -------------------- 2. 职级表（稳定维度） --------------------
CREATE EXTERNAL TABLE IF NOT EXISTS ods_job_level (
  level_code   STRING    COMMENT '职级编码 P4~P8',
  level_title  STRING    COMMENT '职级名称',
  min_salary   INT       COMMENT '最低月薪',
  max_salary   INT       COMMENT '最高月薪',
  sort_order   INT       COMMENT '排序权重'
)
PARTITIONED BY (dt STRING)
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/hr_dw/ods_job_level'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- -------------------- 3. 员工表 --------------------
-- 关键：emp_id 为主键，quit_date 为离职日期（空=在职）
-- ODS 层保留全量，包含历史离职员工
CREATE EXTERNAL TABLE IF NOT EXISTS ods_employee (
  emp_id        BIGINT      COMMENT '员工ID（主键）',
  emp_no        STRING      COMMENT '工号',
  emp_name      STRING      COMMENT '姓名',
  gender        STRING      COMMENT '性别',
  age           INT         COMMENT '年龄',
  dept_id       INT         COMMENT '部门ID',
  level_code    STRING      COMMENT '职级',
  hire_date     STRING      COMMENT '入职日期 yyyy-MM-dd',
  quit_date     STRING      COMMENT '离职日期 yyyy-MM-dd（空=在职）',
  status        STRING      COMMENT '状态：在职/离职',
  source_type   STRING      COMMENT '入职渠道（社会招聘/校招/内推等）'
)
PARTITIONED BY (dt STRING)
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/hr_dw/ods_employee'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- -------------------- 4. 招聘记录表 --------------------
-- 漏斗字段：screen_pass → first_pass → second_pass → final_pass → offer_sent
CREATE EXTERNAL TABLE IF NOT EXISTS ods_recruit (
  recruit_id       STRING    COMMENT '招聘记录ID',
  candidate_id     STRING    COMMENT '候选人ID',
  emp_id           BIGINT    COMMENT '入职后的员工ID（空=未入职）',
  target_dept_id   INT       COMMENT '应聘部门',
  target_level     STRING    COMMENT '应聘职级',
  source_channel   STRING    COMMENT '投递渠道',
  apply_date       STRING    COMMENT '投递日期',
  screen_pass      INT       COMMENT '初筛通过 0/1',
  first_pass       INT       COMMENT '一面通过 0/1',
  second_pass      INT       COMMENT '二面通过 0/1',
  final_pass       INT       COMMENT '终面通过 0/1',
  offer_sent       INT       COMMENT '发offer 0/1',
  final_result     STRING    COMMENT '最终结果：已入职/放弃offer/未通过'
)
PARTITIONED BY (dt STRING)
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/hr_dw/ods_recruit'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- -------------------- 5. 薪资流水表 --------------------
-- pay_year + pay_month 可联合做按月分区（DWD 层优化）
CREATE EXTERNAL TABLE IF NOT EXISTS ods_salary (
  salary_id           STRING    COMMENT '薪资记录ID',
  emp_id              BIGINT    COMMENT '员工ID',
  dept_id             INT       COMMENT '部门ID（冗余）',
  level_code          STRING    COMMENT '职级（冗余）',
  pay_year            INT       COMMENT '发薪年份',
  pay_month           INT       COMMENT '发薪月份 1-12',
  base_salary         INT       COMMENT '基本工资',
  performance_bonus   INT       COMMENT '绩效奖金',
  overtime_pay        INT       COMMENT '加班费',
  deduct_tax          INT       COMMENT '个税扣除',
  deduct_social       INT       COMMENT '社保扣除',
  net_salary          INT       COMMENT '实发工资',
  pay_date            STRING    COMMENT '发薪日期 yyyy-MM-dd'
)
PARTITIONED BY (dt STRING)
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/hr_dw/ods_salary'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- -------------------- 6. 绩效表 --------------------
CREATE EXTERNAL TABLE IF NOT EXISTS ods_performance (
  perf_id        STRING    COMMENT '绩效记录ID',
  emp_id         BIGINT    COMMENT '员工ID',
  dept_id        INT       COMMENT '部门ID（冗余）',
  perf_year      INT       COMMENT '绩效年份',
  perf_quarter   STRING    COMMENT '季度 Q1/Q2/Q3/Q4',
  perf_score     FLOAT     COMMENT '绩效分数',
  perf_rating    STRING    COMMENT '评级 S/A/B/C/D',
  bonus          INT       COMMENT '绩效奖金'
)
PARTITIONED BY (dt STRING)
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/hr_dw/ods_performance'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- =====================================================================
-- ODS 装载语句示例（首次全量，后续增量）
-- =====================================================================

-- 1) 手动一次性 LOAD（模拟 Sqoop 已经把 CSV 传到 HDFS）
-- LOAD DATA INPATH '/user/hdfs/landing/hr_department.csv'
-- INTO TABLE ods_department PARTITION (dt='2025-12-31');

-- LOAD DATA INPATH '/user/hdfs/landing/hr_employee.csv'
-- INTO TABLE ods_employee PARTITION (dt='2025-12-31');

-- LOAD DATA INPATH '/user/hdfs/landing/hr_recruit.csv'
-- INTO TABLE ods_recruit PARTITION (dt='2025-12-31');

-- LOAD DATA INPATH '/user/hdfs/landing/hr_salary.csv'
-- INTO TABLE ods_salary PARTITION (dt='2025-12-31');

-- LOAD DATA INPATH '/user/hdfs/landing/hr_performance.csv'
-- INTO TABLE ods_performance PARTITION (dt='2025-12-31');
