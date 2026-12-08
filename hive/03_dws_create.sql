-- =====================================================================
-- DWS 层（Data Warehouse Summary）
-- 作用：主题宽表 + 轻度汇总，服务 ADS 应用层直接取数
-- 分区策略：按统计周期（年/月/季）分区
-- =====================================================================

USE hr_dw;

-- =====================================================================
-- 1. 招聘漏斗日汇总表
--    按 统计日期 × 部门 × 渠道 聚合，6 个漏斗节点的人数与转化率
-- =====================================================================
CREATE TABLE IF NOT EXISTS dws_recruit_funnel_df (
  funnel_date          STRING    COMMENT '统计日期（投递日期）',
  dept_id              INT       COMMENT '部门ID',
  dept_name            STRING    COMMENT '部门名称',
  source_channel       STRING    COMMENT '投递渠道',
  applied_cnt          BIGINT    COMMENT '投递人数',
  screen_pass_cnt      BIGINT    COMMENT '初筛通过',
  first_pass_cnt       BIGINT    COMMENT '一面通过',
  second_pass_cnt      BIGINT    COMMENT '二面通过',
  final_pass_cnt       BIGINT    COMMENT '终面通过',
  offer_sent_cnt       BIGINT    COMMENT '发 offer 数',
  onboard_cnt          BIGINT    COMMENT '实际入职数',
  screen_pass_rate     DOUBLE    COMMENT '初筛通过率 %',
  first_pass_rate      DOUBLE    COMMENT '一面通过率 %',
  second_pass_rate     DOUBLE    COMMENT '二面通过率 %',
  final_pass_rate      DOUBLE    COMMENT '终面通过率 %',
  offer_accept_rate    DOUBLE    COMMENT 'offer 接受率 %'
)
PARTITIONED BY (apply_year_month STRING COMMENT 'yyyy-MM')
STORED AS PARQUET;

INSERT OVERWRITE TABLE dws_recruit_funnel_df PARTITION (apply_year_month)
SELECT
  apply_date                                AS funnel_date,
  target_dept_id                            AS dept_id,
  MAX(target_dept_name)                     AS dept_name,
  source_channel,
  COUNT(*)                                  AS applied_cnt,
  SUM(screen_pass)                          AS screen_pass_cnt,
  SUM(first_pass)                           AS first_pass_cnt,
  SUM(second_pass)                          AS second_pass_cnt,
  SUM(final_pass)                           AS final_pass_cnt,
  SUM(offer_sent)                           AS offer_sent_cnt,
  SUM(CASE WHEN final_result = '已入职' THEN 1 ELSE 0 END) AS onboard_cnt,
  -- 通过率：本节点通过 / 上一节点通过
  ROUND(AVG(screen_pass) * 100, 2)           AS screen_pass_rate,
  ROUND(AVG(first_pass) * 100, 2)            AS first_pass_rate,
  ROUND(AVG(second_pass) * 100, 2)           AS second_pass_rate,
  ROUND(AVG(final_pass) * 100, 2)            AS final_pass_rate,
  ROUND(SUM(CASE WHEN final_result = '已入职' THEN 1 ELSE 0 END)
        / NULLIF(SUM(offer_sent), 0) * 100, 2) AS offer_accept_rate,
  apply_month
FROM dwd_recruit_detail
GROUP BY apply_date, target_dept_id, source_channel, apply_month;


-- =====================================================================
-- 2. 员工留存 Cohort 表
--    每行：cohort（入职月份） + 第 N 个月 留存人数
--    面试高频词：Cohort Analysis（同期群分析）
-- =====================================================================
CREATE TABLE IF NOT EXISTS dws_retention_month_df (
  cohort_month    STRING    COMMENT '入职月份 yyyy-MM',
  dept_id         INT       COMMENT '部门',
  dept_name       STRING    COMMENT '部门名称',
  cohort_size     BIGINT    COMMENT 'cohort 总人数',
  M0_cnt          BIGINT    COMMENT '第 0 个月（入职当月）人数',
  M1_cnt          BIGINT    COMMENT '第 1 个月留存',
  M3_cnt          BIGINT    COMMENT '第 3 个月留存',
  M6_cnt          BIGINT    COMMENT '第 6 个月留存',
  M12_cnt         BIGINT    COMMENT '第 12 个月留存',
  M1_rate         DOUBLE    COMMENT 'M1 留存率 %',
  M3_rate         DOUBLE    COMMENT 'M3 留存率 %',
  M6_rate         DOUBLE    COMMENT 'M6 留存率 %',
  M12_rate        DOUBLE    COMMENT 'M12 留存率 %'
)
PARTITIONED BY (dt STRING COMMENT '快照日期')
STORED AS PARQUET;

INSERT OVERWRITE TABLE dws_retention_month_df PARTITION (dt='${biz_date}')
SELECT
  cohort_month,
  dept_id,
  dept_name,
  COUNT(*) AS cohort_size,
  SUM(CASE WHEN months_since_hire >= 0  THEN 1 ELSE 0 END) AS M0_cnt,
  SUM(CASE WHEN months_since_hire >= 1  THEN 1 ELSE 0 END) AS M1_cnt,
  SUM(CASE WHEN months_since_hire >= 3  THEN 1 ELSE 0 END) AS M3_cnt,
  SUM(CASE WHEN months_since_hire >= 6  THEN 1 ELSE 0 END) AS M6_cnt,
  SUM(CASE WHEN months_since_hire >= 12 THEN 1 ELSE 0 END) AS M12_cnt,
  -- 留存率 = 月末仍在职 / cohort 总人数
  ROUND(SUM(CASE WHEN months_since_hire >= 1  THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) AS M1_rate,
  ROUND(SUM(CASE WHEN months_since_hire >= 3  THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) AS M3_rate,
  ROUND(SUM(CASE WHEN months_since_hire >= 6  THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) AS M6_rate,
  ROUND(SUM(CASE WHEN months_since_hire >= 12 THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) AS M12_rate
FROM (
  SELECT
    emp_id,
    dept_id,
    dept_name,
    SUBSTR(hire_date, 1, 7) AS cohort_month,
    -- 员工在 cohort 入职后的各月份是否仍在职
    DATEDIFF(
      -- 今天（或离职日期）与入职日期的月份差
      MONTHS_BETWEEN(
        CASE WHEN quit_date IS NULL THEN TO_DATE('${biz_date}')
             ELSE TO_DATE(quit_date) END,
        TO_DATE(hire_date)
      ),
      0
    ) AS months_since_hire
  FROM dim_employee_scd2
  WHERE hire_date >= '2020-01-01'   -- 只取分析期内入职的
) t
GROUP BY cohort_month, dept_id, dept_name;


-- =====================================================================
-- 3. 部门月度薪资宽表
--    均薪 + 分位数 + 最高/最低 + 薪资带人数
-- =====================================================================
CREATE TABLE IF NOT EXISTS dws_salary_dept_month_df (
  pay_month      STRING    COMMENT '发薪月份 yyyyMM',
  dept_id        INT       COMMENT '部门',
  dept_name      STRING    COMMENT '部门名称',
  headcount      BIGINT    COMMENT '本月领薪人数',
  avg_salary     DOUBLE    COMMENT '人均实发工资',
  median_salary  DOUBLE    COMMENT '实发工资中位数（50 分位）',
  p25_salary     DOUBLE    COMMENT '25 分位',
  p75_salary     DOUBLE    COMMENT '75 分位',
  max_salary     INT       COMMENT '最高实发',
  min_salary     INT       COMMENT '最低实发',
  total_payroll  BIGINT    COMMENT '部门薪资总额'
)
PARTITIONED BY (dt STRING COMMENT '统计批次日期')
STORED AS PARQUET;

INSERT OVERWRITE TABLE dws_salary_dept_month_df PARTITION (dt='${biz_date}')
SELECT
  pay_month,
  dept_id,
  MAX(dept_name)                                                     AS dept_name,
  COUNT(DISTINCT emp_id)                                             AS headcount,
  ROUND(AVG(net_salary), 2)                                          AS avg_salary,
  PERCENTILE_APPROX(net_salary, 0.5)                                 AS median_salary,
  PERCENTILE_APPROX(net_salary, 0.25)                                AS p25_salary,
  PERCENTILE_APPROX(net_salary, 0.75)                                AS p75_salary,
  MAX(net_salary)                                                    AS max_salary,
  MIN(net_salary)                                                    AS min_salary,
  SUM(net_salary)                                                    AS total_payroll
FROM dwd_salary_detail
GROUP BY pay_month, dept_id;


-- =====================================================================
-- 4. 部门季度绩效宽表
-- =====================================================================
CREATE TABLE IF NOT EXISTS dws_perf_dept_quarter_df (
  perf_year         INT       COMMENT '年份',
  perf_quarter      STRING    COMMENT 'Q1~Q4',
  dept_id           INT       COMMENT '部门',
  dept_name         STRING    COMMENT '部门名称',
  rated_headcount   BIGINT    COMMENT '参评人数',
  avg_score         DOUBLE    COMMENT '部门平均绩效分',
  s_cnt             BIGINT    COMMENT 'S 评级人数',
  a_cnt             BIGINT    COMMENT 'A 评级人数',
  b_cnt             BIGINT    COMMENT 'B 评级人数',
  c_cnt             BIGINT    COMMENT 'C 评级人数',
  d_cnt             BIGINT    COMMENT 'D 评级人数',
  s_ratio           DOUBLE    COMMENT 'S 占比 %',
  a_ratio           DOUBLE    COMMENT 'A 占比 %'
)
PARTITIONED BY (perf_year_quarter STRING COMMENT 'yyyyQn')
STORED AS PARQUET;

INSERT OVERWRITE TABLE dws_perf_dept_quarter_df PARTITION (perf_year_quarter)
SELECT
  perf_year, perf_quarter,
  dept_id, MAX(dept_name) AS dept_name,
  COUNT(*) AS rated_headcount,
  ROUND(AVG(perf_score), 2) AS avg_score,
  SUM(CASE WHEN perf_rating = 'S' THEN 1 ELSE 0 END) AS s_cnt,
  SUM(CASE WHEN perf_rating = 'A' THEN 1 ELSE 0 END) AS a_cnt,
  SUM(CASE WHEN perf_rating = 'B' THEN 1 ELSE 0 END) AS b_cnt,
  SUM(CASE WHEN perf_rating = 'C' THEN 1 ELSE 0 END) AS c_cnt,
  SUM(CASE WHEN perf_rating = 'D' THEN 1 ELSE 0 END) AS d_cnt,
  ROUND(SUM(CASE WHEN perf_rating = 'S' THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) AS s_ratio,
  ROUND(SUM(CASE WHEN perf_rating = 'A' THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) AS a_ratio,
  perf_year_quarter
FROM dwd_performance_detail
GROUP BY perf_year, perf_quarter, dept_id, perf_year_quarter;
