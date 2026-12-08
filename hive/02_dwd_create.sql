-- =====================================================================
-- DWD 层（Data Warehouse Detail）
-- 作用：明细数据层，完成 3 件事
--   1. 清洗：去空、去重、枚举归一、类型转换
--   2. 关联：补充维度属性（部门名称、职级名称）
--   3. 建模：SCD2 拉链表记录缓慢变化维（员工状态变更）
-- 分区策略：事实表按业务日期分区，维度表按 dt 分区（快照）
-- 分桶策略：事实表按高频 join 的维度分桶（dept_id），减少 shuffle
-- =====================================================================

USE hr_dw;

-- =====================================================================
-- 维度层 DIM（缓慢变化维处理）
-- =====================================================================

-- -------------------- 1. 部门维度（稳定维，基本不变） --------------------
CREATE TABLE IF NOT EXISTS dim_department (
  dept_id      INT       COMMENT '部门ID',
  dept_name    STRING    COMMENT '部门名称',
  dept_type    STRING    COMMENT '部门类型',
  city         STRING    COMMENT '所在城市'
)
PARTITIONED BY (dt STRING COMMENT '快照日期')
STORED AS PARQUET;

INSERT OVERWRITE TABLE dim_department PARTITION (dt='${biz_date}')
SELECT dept_id, dept_name, dept_type, city
FROM ods_department
WHERE dt='${biz_date}';

-- -------------------- 2. 职级维度（稳定维） --------------------
CREATE TABLE IF NOT EXISTS dim_job_level (
  level_code   STRING    COMMENT '职级编码',
  level_title  STRING    COMMENT '职级名称',
  min_salary   INT       COMMENT '下限月薪',
  max_salary   INT       COMMENT '上限月薪',
  sort_order   INT       COMMENT '排序'
)
PARTITIONED BY (dt STRING)
STORED AS PARQUET;

INSERT OVERWRITE TABLE dim_job_level PARTITION (dt='${biz_date}')
SELECT level_code, level_title, min_salary, max_salary, sort_order
FROM ods_job_level
WHERE dt='${biz_date}';

-- =====================================================================
-- ⭐ 3. 员工维度（SCD Type 2 拉链表）——整个数仓的核心亮点
-- ---------------------------------------------------------------------
-- 什么是 SCD2？
--   员工是缓慢变化维：会调部门、调职级、离职
--   SCD2 用"开区间 + 结束时间 + 当前标记"保存每次变更历史
--
-- 字段说明：
--   effective_start_date  生效开始（闭区间）
--   effective_end_date    生效结束（开区间），'9999-12-31' 表示当前有效
--   is_current            1=当前有效，0=历史
--   current_status        状态快照（冗余，方便查询）
--
-- 面试高频问法：
--   Q1 为什么选 SCD2 而不是 SCD1（直接覆盖）？
--   A 因为要算"2023 年时张三属于哪个部门"，SCD1 会丢失历史归属
--   Q2 拉链表怎么处理重复跑批？
--   A 每次跑批用 INSERT OVERWRITE + 全量重建，历史分区不动
--   Q3 拉链表占空间大怎么办？
--   A 稳定维变更频率低（一年 1-2 次），膨胀有限；用 ORC + 压缩
-- =====================================================================

CREATE TABLE IF NOT EXISTS dim_employee_scd2 (
  emp_id                 BIGINT       COMMENT '员工ID（拉链主键）',
  emp_no                 STRING       COMMENT '工号',
  emp_name               STRING       COMMENT '姓名',
  gender                 STRING       COMMENT '性别',
  age                    INT          COMMENT '年龄',
  dept_id                INT          COMMENT '所属部门',
  dept_name              STRING       COMMENT '部门名称（冗余）',
  dept_type              STRING       COMMENT '部门类型（冗余）',
  level_code             STRING       COMMENT '职级编码',
  level_title            STRING       COMMENT '职级名称（冗余）',
  hire_date              STRING       COMMENT '入职日期',
  quit_date              STRING       COMMENT '离职日期',
  current_status         STRING       COMMENT '状态快照 在职/离职',
  source_type            STRING       COMMENT '入职渠道',
  effective_start_date   STRING       COMMENT '当前记录生效起点（闭）',
  effective_end_date     STRING       COMMENT '当前记录生效终点（开），9999-12-31=当前有效',
  is_current             TINYINT      COMMENT '1=当前有效 0=历史'
)
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

-- 拉链表装载（首次全量 + 每次增量合并）
-- 第一次跑：把 ODS 初始快照转成一条 current 记录
INSERT OVERWRITE TABLE dim_employee_scd2
SELECT
  e.emp_id, e.emp_no, e.emp_name, e.gender, e.age,
  e.dept_id,
  d.dept_name,     -- 关联部门维
  d.dept_type,
  e.level_code,
  l.level_title,   -- 关联职级维
  e.hire_date,
  COALESCE(e.quit_date, '9999-12-31') AS quit_date_show,
  e.status AS current_status,
  e.source_type,
  e.hire_date AS effective_start_date,
  COALESCE(e.quit_date, '9999-12-31') AS effective_end_date,
  CASE WHEN e.quit_date IS NULL THEN 1 ELSE 0 END AS is_current
FROM ods_employee e
LEFT JOIN dim_department d
  ON e.dept_id = d.dept_id AND d.dt = '${biz_date}'
LEFT JOIN dim_job_level l
  ON e.level_code = l.level_code AND l.dt = '${biz_date}'
WHERE e.dt = '${biz_date}';

-- 后续增量合并（模拟拉链合并逻辑，面试会问到）
-- 思路：
--   new_rows = ODS 新快照中发生变更的员工（部门/职级/状态变化）
--   old_current = 原拉链表中 is_current=1 的记录
--   合并：old_current 遇到变更员工 → 把 effective_end_date 切到变更日，is_current=0
--         new_rows → 插入新记录（effective_start_date=变更日，is_current=1）
-- SQL 省略（篇幅，实际项目中用 Spark SQL 的 FULL OUTER JOIN 实现）


-- =====================================================================
-- 事实层 DWD
-- =====================================================================

-- -------------------- 4. 招聘事实表 --------------------
-- 分区：按 apply_date 年月
-- 分桶：按 target_dept_id（高频 join 部门维）
-- Bucket 后 join 部门维时两边同桶 → 避免 shuffle
CREATE TABLE IF NOT EXISTS dwd_recruit_detail (
  recruit_id       STRING    COMMENT '招聘记录ID',
  candidate_id     STRING    COMMENT '候选人ID',
  emp_id           BIGINT    COMMENT '入职后的员工ID',
  target_dept_id   INT       COMMENT '应聘部门',
  target_dept_name STRING    COMMENT '应聘部门名称（关联）',
  target_level     STRING    COMMENT '应聘职级',
  level_title      STRING    COMMENT '职级名称',
  source_channel   STRING    COMMENT '投递渠道',
  apply_date       STRING    COMMENT '投递日期',
  apply_dt         DATE      COMMENT '投递日期（DATE 类型，方便按日期计算）',
  screen_pass      INT       COMMENT '初筛通过 0/1',
  first_pass       INT       COMMENT '一面通过 0/1',
  second_pass      INT       COMMENT '二面通过 0/1',
  final_pass       INT       COMMENT '终面通过 0/1',
  offer_sent       INT       COMMENT '发offer 0/1',
  final_result     STRING    COMMENT '最终结果',
  hire_days        INT       COMMENT '从投递到入职的天数（仅已入职）'
)
PARTITIONED BY (apply_month STRING COMMENT 'yyyy-MM')
CLUSTERED BY (target_dept_id) INTO 8 BUCKETS
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

INSERT OVERWRITE TABLE dwd_recruit_detail PARTITION (apply_month)
SELECT
  r.recruit_id,
  r.candidate_id,
  r.emp_id,
  r.target_dept_id,
  d.dept_name         AS target_dept_name,
  r.target_level,
  l.level_title,
  r.source_channel,
  r.apply_date,
  TO_DATE(r.apply_date) AS apply_dt,
  r.screen_pass,
  r.first_pass,
  r.second_pass,
  r.final_pass,
  r.offer_sent,
  r.final_result,
  -- 计算从投递到入职耗时（用 SCD2 员工的 hire_date）
  DATEDIFF(
    TO_DATE(COALESCE(e.hire_date, '9999-12-31')),
    TO_DATE(r.apply_date)
  ) AS hire_days,
  SUBSTR(r.apply_date, 1, 7) AS apply_month
FROM ods_recruit r
LEFT JOIN dim_department d
  ON r.target_dept_id = d.dept_id AND d.dt = '${biz_date}'
LEFT JOIN dim_job_level l
  ON r.target_level = l.level_code AND l.dt = '${biz_date}'
LEFT JOIN ods_employee e
  ON r.emp_id = e.emp_id AND e.dt = '${biz_date}'
WHERE r.dt = '${biz_date}';


-- -------------------- 5. 薪资事实表 --------------------
-- 分区：pay_month（yyyyMM）
-- 分桶：dept_id，和部门维、员工 SCD2 做 join
CREATE TABLE IF NOT EXISTS dwd_salary_detail (
  salary_id           STRING    COMMENT '薪资记录ID',
  emp_id              BIGINT    COMMENT '员工ID',
  dept_id             INT       COMMENT '发薪时的部门',
  dept_name           STRING    COMMENT '部门名称（关联）',
  level_code          STRING    COMMENT '发薪时的职级',
  level_title         STRING    COMMENT '职级名称',
  gender              STRING    COMMENT '员工性别（关联 SCD2）',
  pay_year            INT       COMMENT '发薪年份',
  pay_month_num       INT       COMMENT '发薪月份 1-12',
  base_salary         INT       COMMENT '基本工资',
  performance_bonus   INT       COMMENT '绩效奖金',
  overtime_pay        INT       COMMENT '加班费',
  deduct_tax          INT       COMMENT '个税扣除',
  deduct_social       INT       COMMENT '社保扣除',
  net_salary          INT       COMMENT '实发工资',
  pay_date            STRING    COMMENT '发薪日期'
)
PARTITIONED BY (pay_month STRING COMMENT 'yyyyMM')
CLUSTERED BY (dept_id) INTO 8 BUCKETS
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

INSERT OVERWRITE TABLE dwd_salary_detail PARTITION (pay_month)
SELECT
  s.salary_id,
  s.emp_id,
  s.dept_id,
  d.dept_name,
  s.level_code,
  l.level_title,
  e.gender,   -- 关联 SCD2 员工维度（当前有效版本）
  s.pay_year,
  s.pay_month AS pay_month_num,
  s.base_salary,
  s.performance_bonus,
  s.overtime_pay,
  s.deduct_tax,
  s.deduct_social,
  s.net_salary,
  s.pay_date,
  CONCAT(s.pay_year, LPAD(s.pay_month, 2, '0')) AS pay_month
FROM ods_salary s
LEFT JOIN dim_department d
  ON s.dept_id = d.dept_id AND d.dt = '${biz_date}'
LEFT JOIN dim_job_level l
  ON s.level_code = l.level_code AND l.dt = '${biz_date}'
LEFT JOIN dim_employee_scd2 e
  ON s.emp_id = e.emp_id
 AND e.is_current = 1
WHERE s.dt = '${biz_date}';


-- -------------------- 6. 绩效事实表 --------------------
-- 分区：perf_year_quarter（yyyyQn）
CREATE TABLE IF NOT EXISTS dwd_performance_detail (
  perf_id        STRING    COMMENT '绩效记录ID',
  emp_id         BIGINT    COMMENT '员工ID',
  dept_id        INT       COMMENT '部门',
  dept_name      STRING    COMMENT '部门名称',
  gender         STRING    COMMENT '性别（关联 SCD2）',
  perf_year      INT       COMMENT '绩效年份',
  perf_quarter   STRING    COMMENT '季度 Q1~Q4',
  perf_score     FLOAT     COMMENT '绩效分数',
  perf_rating    STRING    COMMENT '评级 S/A/B/C/D',
  bonus          INT       COMMENT '季度绩效奖金'
)
PARTITIONED BY (perf_year_quarter STRING COMMENT 'yyyyQn')
CLUSTERED BY (dept_id) INTO 8 BUCKETS
STORED AS ORC
TBLPROPERTIES ('orc.compress' = 'SNAPPY');

INSERT OVERWRITE TABLE dwd_performance_detail PARTITION (perf_year_quarter)
SELECT
  p.perf_id,
  p.emp_id,
  p.dept_id,
  d.dept_name,
  e.gender,
  p.perf_year,
  p.perf_quarter,
  p.perf_score,
  p.perf_rating,
  p.bonus,
  CONCAT(p.perf_year, p.perf_quarter) AS perf_year_quarter
FROM ods_performance p
LEFT JOIN dim_department d
  ON p.dept_id = d.dept_id AND d.dt = '${biz_date}'
LEFT JOIN dim_employee_scd2 e
  ON p.emp_id = e.emp_id AND e.is_current = 1
WHERE p.dt = '${biz_date}';


-- -------------------- 7. 离职事件事实表 --------------------
-- 由 SCD2 拉链表派生，方便做离职 cohort 分析
-- 每个离职员工一条记录，离职日期 = effective_end_date（即 quit_date）
CREATE TABLE IF NOT EXISTS dwd_quit_event (
  quit_id        STRING    COMMENT '离职记录ID',
  emp_id         BIGINT    COMMENT '离职员工ID',
  emp_name       STRING    COMMENT '姓名',
  gender         STRING    COMMENT '性别',
  age_at_quit    INT       COMMENT '离职时年龄',
  dept_id        INT       COMMENT '离职前部门',
  dept_name      STRING    COMMENT '部门名称',
  level_code     STRING    COMMENT '离职前职级',
  quit_date      STRING    COMMENT '离职日期',
  quit_year      INT       COMMENT '离职年份',
  quit_month     INT       COMMENT '离职月份',
  tenure_days    INT       COMMENT '在职天数',
  tenure_years   INT       COMMENT '在职年数（向下取整）'
)
PARTITIONED BY (quit_year_month STRING COMMENT 'yyyyMM')
STORED AS ORC;

INSERT OVERWRITE TABLE dwd_quit_event PARTITION (quit_year_month)
SELECT
  CONCAT('Q', emp_id, effective_end_date) AS quit_id,
  emp_id, emp_name, gender,
  age,
  dept_id, dept_name,
  level_code,
  effective_end_date AS quit_date,
  YEAR(TO_DATE(effective_end_date)) AS quit_year,
  MONTH(TO_DATE(effective_end_date)) AS quit_month,
  DATEDIFF(TO_DATE(effective_end_date), TO_DATE(hire_date)) AS tenure_days,
  INT((DATEDIFF(TO_DATE(effective_end_date), TO_DATE(hire_date))) / 365) AS tenure_years,
  SUBSTR(effective_end_date, 1, 7) AS quit_year_month
FROM dim_employee_scd2
WHERE is_current = 0;   -- 历史版本中 is_current=0 的即是离职记录
