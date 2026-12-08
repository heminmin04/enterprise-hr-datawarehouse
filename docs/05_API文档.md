# API 接口文档

| 项 | 内容 |
|---|---|
| 基础地址 | `http://127.0.0.1:5000` |
| 认证方式 | 基于 Cookie 的 Session（登录后自动携带） |
| 返回格式 | `{"code": 0, "msg": "success", "data": {...}}`，`code=0` 表示成功 |

---

## 0 通用说明

| code | 含义 |
|---|---|
| 0 | 成功 |
| 400 | 参数错误 / 业务校验不通过 |
| 401 | 未登录或会话过期 |
| 403 | 无权限 |
| 404 | 接口不存在 |
| 500 | 服务器内部错误 |

---

## 1 认证模块

### 1.1 注册

`POST /api/auth/register`

**请求体（JSON）**

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| username | string | 是 | 4–20 位字母/数字/下划线 |
| password | string | 是 | 至少 6 位 |
| real_name | string | 是 | 真实姓名 |
| role | string | 是 | `admin` 校级 / `college` 学院 |
| college_id | int | 学院必填 | 所属学院 ID |

**响应示例**

```json
{"code": 0, "msg": "注册成功", "data": {"id": 3, "username": "teacher01", "role": "college"}}
```

**失败示例**

```json
{"code": 400, "msg": "用户名已存在", "data": null}
```

---

### 1.2 登录

`POST /api/auth/login`

```json
{"username": "admin", "password": "admin123"}
```

**响应**

```json
{"code": 0, "msg": "登录成功",
 "data": {"id": 1, "username": "admin", "real_name": "校级管理员", "role": "admin", "college_id": null}}
```

失败统一返回"用户名或密码错误"，不区分账号是否存在。

---

### 1.3 退出

`POST /api/auth/logout` → 清空会话

### 1.4 当前用户

`GET /api/auth/me`（需登录）

```json
{"code": 0, "data": {"id": 2, "username": "soft_admin", "role": "college",
 "college_id": 2, "college_name": "软件学院"}}
```

### 1.5 学院列表

`GET /api/auth/colleges`（无需登录）

```json
{"code": 0, "data": [{"id": 1, "college_code": "AI", "college_name": "人工智能学院"}]}
```

---

## 2 看板模块

### 2.1 筛选选项

`GET /api/dashboard/filters`

返回可用的学院、专业、学历列表。学院账号只会看到自己的学院。

### 2.2 看板总览

`GET /api/dashboard/overview`

| 参数 | 类型 | 说明 |
|---|---|---|
| college_id | int | 可选，学院过滤；**学院账号传了也无效** |
| major | string | 可选，专业过滤 |
| education | string | 可选，学历过滤 |

**响应结构**

```json
{"code": 0, "data": {
  "summary": {"total": 10000, "employed": 5022, "emp_rate": 50.22,
              "avg_salary": 9517, "avg_satisfaction": 2.99},
  "destinations": [{"name": "考研", "value": 1710}],
  "majors": [{"name": "计算机", "total": 1028, "emp_rate": 46.6, "avg_salary": 9585}],
  "industries": [{"name": "医疗", "value": 1312}],
  "salary_hist": {"labels": ["6千以下"], "values": [120]},
  "cities": [{"name": "广州", "value": 1080}],
  "internship": {"labels": ["有实习", "无实习"], "total": [5022, 4978],
                 "avg_salary": [9462, 9572], "avg_satisfaction": [2.99, 2.99]},
  "education_stats": {"labels": ["本科"], "avg_salary": [9500], "emp_rate": [50.1]}
}}
```

---

## 3 分析模块

### 3.1 交叉表

`GET /api/analysis/cross?dim1=major&dim2=industry`

**支持的维度**

| 值 | 含义 |
|---|---|
| major | 专业 |
| college | 学院 |
| education | 学历 |
| city | 城市 |
| industry | 行业 |
| destination | 毕业去向 |
| internship | 实习经历 |

**响应**

```json
{"code": 0, "data": {
  "dim1": "major", "dim2": "industry",
  "dim1_label": "专业", "dim2_label": "就业行业",
  "row_names": ["计算机"], "col_names": ["互联网"],
  "matrix": [[128]], "row_totals": [1028], "col_totals": [1161],
  "grand_total": 10000
}}
```

非法维度返回 `code=400`；两维度相同返回 `code=400`。

### 3.2 薪资统计

`GET /api/analysis/salary?dim=city&major=计算机`

```json
{"code": 0, "data": {"dim": "city", "dim_label": "城市",
 "rows": [{"name": "广州", "total": 1080, "avg_salary": 9600,
           "min_salary": 4000, "max_salary": 15000, "avg_sat": 3.01}]}}
```

### 3.3 下钻

`GET /api/analysis/drill?major=计算机`

```json
{"code": 0, "data": {
  "major": "计算机",
  "summary": {"total": 1028, "employed": 479, "emp_rate": 46.6,
              "avg_salary": 9585, "avg_sat": 2.98},
  "destinations": [{"name": "就业", "value": 180}],
  "industries": [{"name": "互联网", "value": 128}],
  "samples": [{"graduate_id": 1, "gender": "男", "education": "本科",
               "destination": "就业", "industry": "互联网",
               "expect_salary": 9000, "city": "北京",
               "satisfaction": 4, "has_internship": "Y"}]
}}
```

### 3.4 导出 Excel

`GET /api/analysis/export?dim1=major&dim2=industry`

返回二进制文件 `就业分析_major_industry.xlsx`，含两个 Sheet。

---

## 4 数据管理模块（仅 admin）

### 4.1 上传导入

`POST /api/data/upload`，`multipart/form-data`，字段名 `file`

**成功响应**

```json
{"code": 0, "msg": "导入完成：新增 10000 行，跳过重复 0 行",
 "data": {"file_name": "xxx.csv", "encoding": "utf-8-sig",
  "stats": {"raw": 10000, "valid": 10000, "dup": 0, "null": 0, "enum": 0, "outlier": 0},
  "inserted": 10000, "skipped": 0}}
```

**失败响应**

```json
{"code": 400, "msg": "缺少必需字段：ID, 性别, 专业, 学历, 毕业去向, 就业行业, 期望薪资, 工作城市, 满意度评分, 是否有实习经历"}
```

### 4.2 导入记录

`GET /api/data/imports?limit=30`

```json
{"code": 0, "data": [{"id": 3, "file_name": "xxx.csv", "data_type": "graduate",
  "total_rows": 10000, "success_rows": 10000, "fail_rows": 0,
  "status": "success", "created_at": "2026-12-07 15:03:43"}]}
```

### 4.3 数据概况

`GET /api/data/overview` → 返回明细总行数与最早/最近入库时间。

---

## 5 其他

| 接口 | 说明 |
|---|---|
| `GET /api/health` | 健康检查，用于部署后确认服务存活 |
| `GET /login` `/register` `/dashboard` `/analysis` `/manage` | 页面路由，未登录跳转到登录页 |
