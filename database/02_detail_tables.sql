-- =============================================================
-- 明细层与维度表（阶段 5）
-- 执行：mysql -u root -p smart_employment < database/02_detail_tables.sql
-- =============================================================
USE smart_employment;

-- -------------------------------------------------------------
-- 1. 补充学院（覆盖真实数据里的 10 个专业）
-- -------------------------------------------------------------
INSERT INTO sys_college (college_code, college_name) VALUES
  ('HUM', '人文学院'),
  ('MED', '医学院')
ON DUPLICATE KEY UPDATE college_name = VALUES(college_name);

-- -------------------------------------------------------------
-- 2. 专业—学院映射表
--    作用：真实数据只有"专业"，没有"学院"；权限过滤需要学院维度
-- -------------------------------------------------------------
DROP TABLE IF EXISTS dim_major_college;
CREATE TABLE dim_major_college (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  major_name   VARCHAR(50) NOT NULL COMMENT '专业名称',
  college_code VARCHAR(20) NOT NULL COMMENT '学院编码',
  PRIMARY KEY (id),
  UNIQUE KEY uk_major (major_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='专业学院映射表';

INSERT INTO dim_major_college (major_name, college_code) VALUES
  ('计算机',     'SOFT'),
  ('电子信息',   'AI'),
  ('机械工程',   'MECH'),
  ('土木工程',   'MECH'),
  ('环境工程',   'MECH'),
  ('金融学',     'ECON'),
  ('市场营销',   'ECON'),
  ('汉语言文学', 'HUM'),
  ('法学',       'HUM'),
  ('临床医学',   'MED');

-- -------------------------------------------------------------
-- 3. 毕业生明细表（DWD 层在 MySQL 的落地表）
-- -------------------------------------------------------------
DROP TABLE IF EXISTS dwd_graduate;
CREATE TABLE dwd_graduate (
  id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  graduate_id    INT          NOT NULL COMMENT '原始数据 ID',
  gender         VARCHAR(4)   NOT NULL COMMENT '男/女',
  major          VARCHAR(50)  NOT NULL COMMENT '专业',
  college_id     INT UNSIGNED NOT NULL COMMENT '所属学院（由映射表得到）',
  education      VARCHAR(10)  NOT NULL COMMENT '本科/硕士/博士',
  destination    VARCHAR(20)  NOT NULL COMMENT '毕业去向',
  industry       VARCHAR(30)  NOT NULL COMMENT '就业行业',
  expect_salary  INT          NOT NULL DEFAULT 0 COMMENT '期望薪资（元）',
  city           VARCHAR(20)  NOT NULL COMMENT '工作城市',
  satisfaction   TINYINT      NOT NULL DEFAULT 0 COMMENT '满意度 1-5',
  has_internship CHAR(1)      NOT NULL DEFAULT 'N' COMMENT 'Y/N',
  is_employed    TINYINT      NOT NULL DEFAULT 0 COMMENT '1=已落实去向',
  source_file    VARCHAR(200) NOT NULL DEFAULT '',
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_major (major),
  KEY idx_college (college_id),
  KEY idx_industry (industry),
  KEY idx_city (city),
  KEY idx_education (education),
  KEY idx_employed (is_employed),
  CONSTRAINT fk_grad_college FOREIGN KEY (college_id) REFERENCES sys_college (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='毕业生就业明细表';
