-- =====================================================================
-- ADS 层（Application Data Store）
-- 作用：直接面向应用（Flask 看板）的指标表，口径固定、查询性能优先
-- 每张表对应一个看板模块，支持按部门/时间筛选
-- =====================================================================

USE hr_dw;

-- =====================================================================
-- ADS-1：看板核心指标卡
--        4 个指标（在职、年度招聘、年度离职、均薪），按部门分区
-- =====================================================================
CREATE TABLE IF NOT EXISTS ads_board_kpi (
  stat_year          INT       COMMENT '统计年度',
  dept_id            INT       COMMENT '部门ID（0=全公司合计）',
  dept_name          STRING    COMMENT '部门名称',
  headcount          BIGINT    COMMENT '在职人数',
  hire_cnt           BIGINT    COMMENT '年度入职人数',
  quit_cnt           BIGINT    COMMENT '年度离职人数',
  turnover_rate      DOUBLE    COMMENT '年度离职率 %',
  avg_salary         DOUBLE    COMMENT '年度人均实发工资',
  total_payroll      BIGINT    COMMENT '年度薪资总额'
)
PARTITIONED BY (dt STRING COMMENT '统计日期（快照日）')
STORED AS PARQUET;

INSERT OVERWRITE TABLE ads_board_kpi PARTITION (dt='${biz_date}')
SELECT
  stat_year, dept_id, dept_name,
  MAX(headcount)                                      AS headcount,
  MAX(hire_cnt)                                       AS hire_cnt,
  MAX(quit_cnt)                                       AS quit_cnt,
  -- 离职率 = 离职 / 年初在职
  ROUND(MAX(quit_cnt) / NULLIF(MAX(headcount), 0) * 100, 2) AS turnover_rate,
  ROUND(AVG(avg_salary_annual), 2)                    AS avg_salary,
  SUM(total_payroll_monthly)                          AS total_payroll
FROM (
  -- 在职 + 招聘 + 离职
  SELECT
    e_year                                                AS stat_year,
    dept_id,
    dept_name,
    MAX(CASE WHEN is_current = 1 THEN 1 ELSE 0 END)       AS headcount,
    SUM(CASE WHEN YEAR(TO_DATE(hire_date)) = e_year
              THEN 1 ELSE 0 END)                          AS hire_cnt,
    SUM(CASE WHEN YEAR(TO_DATE(effective_end_date)) = e_year
              AND is_current = 0 THEN 1 ELSE 0 END)       AS quit_cnt,
    NULL                                                 AS avg_salary_annual,
    NULL                                                 AS total_payroll_monthly
  FROM dim_employee_scd2
  LATERAL VIEW EXPLODE(ARRAY(2020,2021,2022,2023,2024,2025)) t AS e_year
  WHERE hire_date <= CONCAT(e_year, '-12-31')
    AND (quit_date IS NULL OR quit_date >= CONCAT(e_year, '-01-01'))
  GROUP BY e_year, dept_id, dept_name

  UNION ALL

  -- 薪资（聚合进宽表）
  SELECT
    CAST(SUBSTR(pay_month, 1, 4) AS INT) AS stat_year,
    dept_id, MAX(dept_name) AS dept_name,
    NULL AS headcount, NULL AS hire_cnt, NULL AS quit_cnt,
    avg_salary  AS avg_salary_annual,
    total_payroll AS total_payroll_monthly
  FROM dws_salary_dept_month_df
) x
GROUP BY stat_year, dept_id, dept_name;


-- =====================================================================
-- ADS-2：招聘漏斗看板
--        按季度汇总，展示各节点人数 & 通过率
-- =====================================================================
CREATE TABLE IF NOT EXISTS ads_board_recruit_funnel (
  quarter_str          STRING    COMMENT '季度 2025Q4',
  dept_id              INT       COMMENT '部门（0=全公司）',
  dept_name            STRING    COMMENT '部门名称',
  applied_cnt          BIGINT,
  screen_pass_cnt      BIGINT,
  first_pass_cnt       BIGINT,
  second_pass_cnt      BIGINT,
  final_pass_cnt       BIGINT,
  offer_sent_cnt       BIGINT,
  onboard_cnt          BIGINT,
  screen_pass_rate     DOUBLE,
  first_pass_rate      DOUBLE,
  second_pass_rate     DOUBLE,
  final_pass_rate      DOUBLE,
  offer_accept_rate    DOUBLE
)
PARTITIONED BY (dt STRING)
STORED AS PARQUET;

INSERT OVERWRITE TABLE ads_board_recruit_funnel PARTITION (dt='${biz_date}')
SELECT
  CONCAT(SUBSTR(apply_year_month, 1, 4), 'Q', CEIL(CAST(SUBSTR(apply_year_month, 6, 2) AS INT)/3)) AS quarter_str,
  dept_id,
  MAX(dept_name)                                                   AS dept_name,
  SUM(applied_cnt)                                                 AS applied_cnt,
  SUM(screen_pass_cnt)                                             AS screen_pass_cnt,
  SUM(first_pass_cnt)                                              AS first_pass_cnt,
  SUM(second_pass_cnt)                                             AS second_pass_cnt,
  SUM(final_pass_cnt)                                              AS final_pass_cnt,
  SUM(offer_sent_cnt)                                              AS offer_sent_cnt,
  SUM(onboard_cnt)                                                 AS onboard_cnt,
  ROUND(SUM(screen_pass_cnt)   / NULLIF(SUM(applied_cnt),      0) * 100, 2) AS screen_pass_rate,
  ROUND(SUM(first_pass_cnt)    / NULLIF(SUM(screen_pass_cnt),  0) * 100, 2) AS first_pass_rate,
  ROUND(SUM(second_pass_cnt)   / NULLIF(SUM(first_pass_cnt),   0) * 100, 2) AS second_pass_rate,
  ROUND(SUM(final_pass_cnt)    / NULLIF(SUM(second_pass_cnt),  0) * 100, 2) AS final_pass_rate,
  ROUND(SUM(onboard_cnt)       / NULLIF(SUM(offer_sent_cnt),   0) * 100, 2) AS offer_accept_rate
FROM dws_recruit_funnel_df
WHERE apply_year_month >= '2024-01'   -- 看板只看近 2 年
GROUP BY
  CONCAT(SUBSTR(apply_year_month, 1, 4), 'Q', CEIL(CAST(SUBSTR(apply_year_month, 6, 2) AS INT)/3)),
  dept_id;


-- =====================================================================
-- ADS-3：入职留存看板
--        最近 6 个 cohort 的 M1/M3/M6/M12 留存率
-- =====================================================================
CREATE TABLE IF NOT EXISTS ads_board_retention (
  cohort_month    STRING    COMMENT '入职月份 yyyy-MM',
  dept_id         INT       COMMENT '部门',
  dept_name       STRING    COMMENT '部门名称',
  cohort_size     BIGINT,
  M1_rate         DOUBLE,
  M3_rate         DOUBLE,
  M6_rate         DOUBLE,
  M12_rate        DOUBLE
)
PARTITIONED BY (dt STRING)
STORED AS PARQUET;

INSERT OVERWRITE TABLE ads_board_retention PARTITION (dt='${biz_date}')
SELECT
  cohort_month, dept_id, dept_name,
  cohort_size,
  M1_rate, M3_rate, M6_rate, M12_rate
FROM dws_retention_month_df
WHERE cohort_month >= DATE_SUB('${biz_date}', 24)   -- 近 2 年 cohort
ORDER BY cohort_month DESC;


-- =====================================================================
-- ADS-4：薪资分位看板（按部门 + 职级）
-- =====================================================================
CREATE TABLE IF NOT EXISTS ads_board_salary_stat (
  pay_year        INT,
  dept_id         INT,
  dept_name       STRING,
  headcount       BIGINT,
  avg_salary      DOUBLE,
  median_salary   DOUBLE,
  p25_salary      DOUBLE,
  p75_salary      DOUBLE,
  p90_salary      DOUBLE
)
PARTITIONED BY (dt STRING)
STORED AS PARQUET;

INSERT OVERWRITE TABLE ads_board_salary_stat PARTITION (dt='${biz_date}')
SELECT
  CAST(SUBSTR(pay_month, 1, 4) AS INT)        AS pay_year,
  dept_id,
  MAX(dept_name)                              AS dept_name,
  SUM(headcount)                              AS headcount,
  ROUND(AVG(avg_salary), 2)                   AS avg_salary,
  ROUND(AVG(median_salary), 2)                AS median_salary,
  ROUND(AVG(p25_salary), 2)                   AS p25_salary,
  ROUND(AVG(p75_salary), 2)                   AS p75_salary,
  ROUND(AVG(p75_salary + (max_salary - p75_salary)*0.5), 2) AS p90_salary
FROM dws_salary_dept_month_df
WHERE pay_month >= '202401'
GROUP BY CAST(SUBSTR(pay_month, 1, 4) AS INT), dept_id;


-- =====================================================================
-- ADS-5：年度离职率看板
-- =====================================================================
CREATE TABLE IF NOT EXISTS ads_board_turnover (
  quit_year       INT,
  dept_id         INT,
  dept_name       STRING,
  quit_cnt        BIGINT,
  headcount_start BIGINT,
  turnover_rate   DOUBLE
)
PARTITIONED BY (dt STRING)
STORED AS PARQUET;

INSERT OVERWRITE TABLE ads_board_turnover PARTITION (dt='${biz_date}')
SELECT
  quit_year, dept_id, MAX(dept_name) AS dept_name,
  COUNT(*) AS quit_cnt,
  -- 年初在职数：emp_id 在年初仍在有效拉链中的数量
  (SELECT COUNT(*) FROM dim_employee_scd2 s
   WHERE s.dept_id = q.dept_id
     AND TO_DATE(s.hire_date) <= TO_DATE(CONCAT(quit_year, '-01-01'))
     AND TO_DATE(COALESCE(s.effective_end_date, '9999-12-31')) > TO_DATE(CONCAT(quit_year, '-01-01'))
  ) AS headcount_start,
  ROUND(COUNT(*) / NULLIF((SELECT COUNT(*) FROM dim_employee_scd2 s
                           WHERE s.dept_id = q.dept_id
                             AND TO_DATE(s.hire_date) <= TO_DATE(CONCAT(quit_year, '-01-01'))
                             AND TO_DATE(COALESCE(s.effective_end_date, '9999-12-31')) > TO_DATE(CONCAT(quit_year, '-01-01'))), 0) * 100, 2) AS turnover_rate
FROM dwd_quit_event q
GROUP BY quit_year, dept_id;
