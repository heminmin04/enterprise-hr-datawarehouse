# -*- coding: utf-8 -*-
import requests

s = requests.Session()
r = s.post("http://127.0.0.1:5000/api/auth/login", json={"username":"admin","password":"admin123"})
print("登录:", r.json()["code"]==0)

r = s.get("http://127.0.0.1:5000/api/ads/kpi?year=2025")
d = r.json()
print("KPI:", d["code"]==0)
t = d["data"]["total"]
print("  在职=%s 入职=%s 离职=%s 离职率=%s%% 均薪=%s" % (t["headcount"], t["hire_cnt"], t["quit_cnt"], t["turnover_rate"], t["avg_salary"]))

r = s.get("http://127.0.0.1:5000/api/ads/funnel")
d = r.json()
print("漏斗:", d["code"]==0, "条数=%d" % len(d["data"]))
if d["data"]:
    l = d["data"][-1]
    print("  最新季度 %s: 投递=%s 入职=%s" % (l["quarter_str"], l["applied_cnt"], l["onboard_cnt"]))

r = s.get("http://127.0.0.1:5000/api/ads/retention")
print("留存:", r.json()["code"]==0)

r = s.get("http://127.0.0.1:5000/api/ads/salary?year=2025")
print("薪资:", r.json()["code"]==0)

r = s.get("http://127.0.0.1:5000/api/ads/performance?year=2025")
print("绩效:", r.json()["code"]==0)

r = s.get("http://127.0.0.1:5000/api/ads/filters")
d = r.json()
print("筛选器:", d["code"]==0, "年份=", d["data"]["years"])
