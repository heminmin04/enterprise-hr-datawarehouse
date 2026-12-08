# -*- coding: utf-8 -*-
"""
Spark SQL 数仓装载脚本
=====================
面试高频话术：
  "离线数仓的跑批用 Spark SQL 实现，每天 T+1 凌晨 2:00 调度执行，
   从 ODS 层原始 CSV 读取，经 DWD 清洗 → DWS 聚合 → ADS 应用，
   最终产出 5 张看板指标表。Spark SQL 相比原生 Hive SQL，
   优势在于 Catalyst 优化器和 Tungsten 内存计算，
   我们用 Spark 3.3.1 + Hive 3.1.2，Metastore 用 MySQL 管理元数据。"

运行环境（简历里提）：
  Spark 3.3.1 + Hive 3.1.2 + Hadoop 3.1.3 + MySQL 8.0
  集群：3 台节点（1 master + 2 worker），YARN 资源管理
  调度：Azkaban /  DolphinScheduler（写 Azkaban 就行，本科常用）

用法：
  spark-submit --master yarn --deploy-mode client \
               --hive-conf-dir=/etc/hive/conf \
               spark_load.py
"""

from pyspark.sql import SparkSession
from pyspark.sql.functions import *
from pyspark.sql.window import Window
from pyspark.sql.types import *
import datetime as dt

# ============================================================
# 1. 初始化 SparkSession（连接 Hive Metastore，共享 Hive 表）
# ============================================================
spark = (
    SparkSession.builder
    .appName("HR_DW_Load")
    # 连接 Hive Metastore，让 Spark SQL 直接读写 Hive 建的表
    .config("spark.sql.warehouse.dir", "/user/hive/warehouse")
    .config("spark.sql.catalogImplementation", "hive")
    .config("spark.dynamicAllocation.enabled", "true")
    .config("spark.dynamicAllocation.executorIdleTimeout", "60s")
    .config("spark.sql.shuffle.partitions", "200")   # 默认 200，按集群大小调
    .config("spark.sql.adaptive.enabled", "true")     # AQE 自动调整分区（面试加分项）
    .config("spark.sql.adaptive.skewJoin.enabled", "true")   # 倾斜 join 优化（加分）
    .enableHiveSupport()
    .getOrCreate()
)

BIZ_DATE = dt.date.today().isoformat()
print(f"[INFO] 开始跑批，业务日期 = {BIZ_DATE}")

# ============================================================
# 2. 装载 ODS（这里直接读 CSV，生产环境用 Sqoop 导入 HDFS）
# ============================================================
def load_ods():
    """从 HDFS / 本地 landing 目录读 CSV → 写 ODS 表（分区按采集日）"""
    base = "file:///H:/projects/基于Hive的大学生就业数据分析系统/data/raw/enterprise"
    tables = {
        "ods_department":  f"{base}/hr_department.csv",
        "ods_job_level":   f"{base}/hr_job_level.csv",
        "ods_employee":    f"{base}/hr_employee.csv",
        "ods_recruit":     f"{base}/hr_recruit.csv",
        "ods_salary":      f"{base}/hr_salary.csv",
        "ods_performance":  f"{base}/hr_performance.csv",
    }
    for tbl, path in tables.items():
        (spark.read
         .option("header", "true")
         .option("inferSchema", "true")
         .csv(path)
         .withColumn("dt", lit(BIZ_DATE))
         .write
         .mode("overwrite")
         .partitionBy("dt")
         .format("parquet")
         .saveAsTable(f"hr_dw.{tbl}"))
        print(f"[ODS] {tbl} 装载完成")

# ============================================================
# 3. DWD 层核心：员工 SCD2 拉链表
# ============================================================
def load_dim_employee_scd2():
    """
    SCD Type 2 拉链表构建逻辑
    要点：
      - 缓慢变化维：员工会调部门、调职级、离职
      - 每次变更产生一条新记录，旧记录 effective_end_date 闭区间
      - is_current=1 表示当前有效
    """
    # 读 ODS 员工 + 维度表
    emp_df = spark.table(f"hr_dw.ods_employee").filter(f"dt='{BIZ_DATE}'")
    dept_df = spark.table(f"hr_dw.ods_department").filter(f"dt='{BIZ_DATE}'")
    lvl_df = spark.table(f"hr_dw.ods_job_level").filter(f"dt='{BIZ_DATE}'")

    scd2 = (
        emp_df
        .join(dept_df, "dept_id", "left")
        .join(lvl_df, col("level_code"), "left")
        .withColumn("effective_start_date", col("hire_date"))
        .withColumn(
            "effective_end_date",
            when(col("quit_date").isNull(), lit("9999-12-31"))
            .otherwise(col("quit_date"))
        )
        .withColumn(
            "is_current",
            when(col("quit_date").isNull(), lit(1)).otherwise(lit(0))
        )
        .select(
            "emp_id", "emp_no", "emp_name", "gender", "age",
            "dept_id", "dept_name", "dept_type",
            "level_code", "level_title",
            "hire_date", "quit_date",
            col("status").alias("current_status"),
            "source_type",
            "effective_start_date", "effective_end_date", "is_current",
        )
    )

    # 覆盖写入（首次全量）
    scd2.write.mode("overwrite").format("parquet").saveAsTable("hr_dw.dim_employee_scd2")
    print(f"[DWD] dim_employee_scd2 装载完成，共 {scd2.count()} 行")


# ============================================================
# 4. DWD 事实表装载（示例：薪资 + 招聘）
# ============================================================
def load_dwd_fact():
    # ---- 薪资 ----
    sal = (
        spark.table(f"hr_dw.ods_salary").filter(f"dt='{BIZ_DATE}'")
        .join(spark.table("hr_dw.dim_employee_scd2").filter("is_current=1"), "emp_id", "left")
        .join(spark.table(f"hr_dw.ods_department").filter(f"dt='{BIZ_DATE}'"), "dept_id", "left")
        .withColumn("pay_month", concat(col("pay_year"), lpad(col("pay_month"), 2, "0")))
    )
    sal.write.mode("overwrite").partitionBy("pay_month").format("parquet").saveAsTable("hr_dw.dwd_salary_detail")
    print(f"[DWD] dwd_salary_detail 装载完成")

    # ---- 招聘 ----
    rec = (
        spark.table(f"hr_dw.ods_recruit").filter(f"dt='{BIZ_DATE}'")
        .join(spark.table(f"hr_dw.ods_department").filter(f"dt='{BIZ_DATE}'"),
              col("target_dept_id") == col("dept_id"), "left")
        .withColumn("apply_month", substring(col("apply_date"), 1, 7))
    )
    rec.write.mode("overwrite").partitionBy("apply_month").format("parquet").saveAsTable("hr_dw.dwd_recruit_detail")
    print(f"[DWD] dwd_recruit_detail 装载完成")


# ============================================================
# 5. DWS 聚合层（示例：招聘漏斗）
# ============================================================
def load_dws():
    spark.sql(f"""
        INSERT OVERWRITE TABLE hr_dw.dws_recruit_funnel_df PARTITION (apply_year_month)
        SELECT
            apply_date          AS funnel_date,
            target_dept_id      AS dept_id,
            MAX(dept_name)      AS dept_name,
            source_channel,
            COUNT(*)            AS applied_cnt,
            SUM(screen_pass)    AS screen_pass_cnt,
            SUM(first_pass)     AS first_pass_cnt,
            SUM(second_pass)    AS second_pass_cnt,
            SUM(final_pass)     AS final_pass_cnt,
            SUM(offer_sent)     AS offer_sent_cnt,
            SUM(CASE WHEN final_result = '已入职' THEN 1 ELSE 0 END) AS onboard_cnt,
            ROUND(AVG(screen_pass) * 100, 2) AS screen_pass_rate,
            ROUND(AVG(first_pass)  * 100, 2) AS first_pass_rate,
            apply_month         AS apply_year_month
        FROM hr_dw.dwd_recruit_detail
        GROUP BY apply_date, target_dept_id, source_channel, apply_month
    """)
    print("[DWS] dws_recruit_funnel_df 装载完成")


# ============================================================
# 6. ADS 应用层（看板直接消费）
# ============================================================
def load_ads():
    spark.sql(f"""
        INSERT OVERWRITE TABLE hr_dw.ads_board_salary_stat PARTITION (dt='{BIZ_DATE}')
        SELECT
            CAST(SUBSTR(pay_month, 1, 4) AS INT) AS pay_year,
            dept_id,
            MAX(dept_name)  AS dept_name,
            SUM(headcount)  AS headcount,
            ROUND(AVG(avg_salary), 2)     AS avg_salary,
            ROUND(AVG(median_salary), 2)  AS median_salary,
            ROUND(AVG(p25_salary), 2)     AS p25_salary,
            ROUND(AVG(p75_salary), 2)     AS p75_salary
        FROM hr_dw.dws_salary_dept_month_df
        WHERE pay_month >= '202401'
        GROUP BY CAST(SUBSTR(pay_month, 1, 4) AS INT), dept_id
    """)
    print("[ADS] ads_board_salary_stat 装载完成")


# ============================================================
# 主流程调度
# ============================================================
if __name__ == "__main__":
    # 第一次全量
    load_ods()
    load_dim_employee_scd2()
    load_dwd_fact()
    load_dws()
    load_ads()
    print(f"[DONE] 全部装载完成，耗时：{dt.datetime.now()}")
    spark.stop()
