-- =============================================================
-- 智就业 · 大学生就业数据分析平台  业务库表结构（MySQL 8.0）
-- 说明：MySQL 负责“业务与权限”，Hive 负责“离线数仓分析”
-- 执行：mysql -u root -p < database/schema.sql
-- =============================================================

CREATE DATABASE IF NOT EXISTS smart_employment
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_general_ci;

USE smart_employment;

-- -------------------------------------------------------------
-- 1. 学院表：权限隔离的最小单位（校级看全部，学院只看本院）
-- -------------------------------------------------------------
DROP TABLE IF EXISTS sys_college;
CREATE TABLE sys_college (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  college_code VARCHAR(20)  NOT NULL                COMMENT '学院编码，如 AI',
  college_name VARCHAR(50)  NOT NULL                COMMENT '学院名称',
  status       TINYINT      NOT NULL DEFAULT 1      COMMENT '1启用 0停用',
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_college_code (college_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='学院表';

-- -------------------------------------------------------------
-- 2. 用户表：两级权限（admin 校级 / college 学院）
-- -------------------------------------------------------------
DROP TABLE IF EXISTS sys_user;
CREATE TABLE sys_user (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  username      VARCHAR(50)  NOT NULL COMMENT '登录账号',
  password_hash VARCHAR(255) NOT NULL COMMENT 'werkzeug 加密后的密码',
  real_name     VARCHAR(50)  NOT NULL DEFAULT '' COMMENT '真实姓名',
  role          VARCHAR(20)  NOT NULL DEFAULT 'college' COMMENT 'admin=校级管理员 college=学院负责人',
  college_id    INT UNSIGNED NULL COMMENT '学院用户所属学院；校级为 NULL',
  phone         VARCHAR(20)  NULL,
  email         VARCHAR(100) NULL,
  status        TINYINT      NOT NULL DEFAULT 1 COMMENT '1启用 0禁用',
  last_login_at DATETIME     NULL,
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_username (username),
  KEY idx_role (role),
  KEY idx_college (college_id),
  CONSTRAINT fk_user_college FOREIGN KEY (college_id) REFERENCES sys_college (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统用户表';

-- -------------------------------------------------------------
-- 3. 登录日志：谁、什么时候、从哪个 IP 登录、成功与否
-- -------------------------------------------------------------
DROP TABLE IF EXISTS sys_login_log;
CREATE TABLE sys_login_log (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id    INT UNSIGNED NULL COMMENT '登录成功时有值',
  username   VARCHAR(50)  NOT NULL COMMENT '尝试登录的账号',
  login_ip   VARCHAR(64)  NULL,
  user_agent VARCHAR(255) NULL,
  status     TINYINT      NOT NULL COMMENT '1成功 0失败',
  msg        VARCHAR(200) NULL COMMENT '失败原因',
  created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='登录日志表';

-- -------------------------------------------------------------
-- 4. 操作日志：登录后做了什么（导入、导出、改权限等）
-- -------------------------------------------------------------
DROP TABLE IF EXISTS sys_operation_log;
CREATE TABLE sys_operation_log (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id    INT UNSIGNED NULL,
  username   VARCHAR(50)  NOT NULL DEFAULT '',
  module     VARCHAR(50)  NOT NULL COMMENT '模块：auth/data/analysis/manage',
  action     VARCHAR(50)  NOT NULL COMMENT '动作：login/import/export/update',
  detail     VARCHAR(500) NULL COMMENT '操作详情',
  ip         VARCHAR(64)  NULL,
  created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_user (user_id),
  KEY idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='操作日志表';

-- -------------------------------------------------------------
-- 5. 数据导入记录：每次导入的批次、行数、成败，便于追溯
-- -------------------------------------------------------------
DROP TABLE IF EXISTS data_import_log;
CREATE TABLE data_import_log (
  id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  file_name    VARCHAR(200) NOT NULL COMMENT '原始文件名',
  data_type    VARCHAR(20)  NOT NULL COMMENT 'graduate=毕业生问卷 job=招聘岗位',
  total_rows   INT          NOT NULL DEFAULT 0 COMMENT '文件总行数',
  success_rows INT          NOT NULL DEFAULT 0 COMMENT '成功入库行数',
  fail_rows    INT          NOT NULL DEFAULT 0 COMMENT '失败行数',
  status       VARCHAR(20)  NOT NULL DEFAULT 'running' COMMENT 'running/success/failed',
  error_msg    VARCHAR(1000) NULL,
  operator_id  INT UNSIGNED NULL,
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_type (data_type),
  KEY idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据导入记录表';

-- -------------------------------------------------------------
-- 6. 指标结果表（ADS 层落库）：看板直接读这张表，避免每次重算
--    dim_type 例：college / major / industry / city / year
-- -------------------------------------------------------------
DROP TABLE IF EXISTS ads_indicator;
CREATE TABLE ads_indicator (
  id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  indicator_code VARCHAR(50)  NOT NULL COMMENT '指标编码，如 emp_rate / avg_salary',
  indicator_name VARCHAR(50)  NOT NULL COMMENT '指标名称',
  dim_type       VARCHAR(30)  NOT NULL COMMENT '维度类型',
  dim_value      VARCHAR(100) NOT NULL COMMENT '维度值',
  metric_value   DECIMAL(18,4) NOT NULL DEFAULT 0 COMMENT '指标数值',
  stat_year      INT          NOT NULL DEFAULT 0 COMMENT '统计年份，0=全量',
  updated_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_indicator (indicator_code, dim_type, dim_value, stat_year),
  KEY idx_dim (dim_type, stat_year)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='ADS指标结果表';

-- -------------------------------------------------------------
-- 7. 数据字典：行业、单位性质等枚举值，前端下拉框用
-- -------------------------------------------------------------
DROP TABLE IF EXISTS sys_dict;
CREATE TABLE sys_dict (
  id        INT UNSIGNED NOT NULL AUTO_INCREMENT,
  dict_type VARCHAR(50)  NOT NULL COMMENT '类型：industry/company_nature/education',
  dict_code VARCHAR(50)  NOT NULL,
  dict_name VARCHAR(100) NOT NULL,
  sort_no   INT          NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  UNIQUE KEY uk_dict (dict_type, dict_code),
  KEY idx_type (dict_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据字典表';

-- -------------------------------------------------------------
-- 初始化：5 个学院 + 1 个校级管理员（密码明文 admin123，首次启动时由脚本加密写入）
-- -------------------------------------------------------------
INSERT INTO sys_college (college_code, college_name) VALUES
  ('AI',    '人工智能学院'),
  ('SOFT',  '软件学院'),
  ('MECH',  '机电工程学院'),
  ('ECON',  '经济管理学院'),
  ('LANG',  '外国语学院');

INSERT INTO sys_dict (dict_type, dict_code, dict_name, sort_no) VALUES
  ('industry', 'internet',  '互联网/IT',   1),
  ('industry', 'manufact',  '制造业',      2),
  ('industry', 'education', '教育培训',    3),
  ('industry', 'finance',   '金融',        4),
  ('industry', 'retail',    '批发零售',    5),
  ('industry', 'medical',   '医疗健康',    6),
  ('industry', 'construct', '建筑地产',    7),
  ('industry', 'other',     '其他',        8),
  ('company_nature', 'soe',   '国有企业',   1),
  ('company_nature', 'private','民营企业',  2),
  ('company_nature', 'foreign','外资企业',  3),
  ('company_nature', 'public', '事业单位',  4),
  ('company_nature', 'startup','创业公司',  5),
  ('education', 'zhuan',  '专科',  1),
  ('education', 'ben',    '本科',  2),
  ('education', 'shuo',   '硕士',  3),
  ('education', 'bo',     '博士',  4);
