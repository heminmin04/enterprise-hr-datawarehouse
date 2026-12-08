// ============ HR 看板前端脚本 ============
// 对接后端 /api/ads/* 接口（Hive ADS 层）
// 图表：ECharts 5.x（本地 js）

let charts = {};

// -------- 工具 --------
function fmtMoney(v) {
  if (v >= 10000) return (v / 10000).toFixed(2) + " 万";
  return v.toLocaleString();
}
function fmtInt(v) { return (v || 0).toLocaleString(); }
function fmtPct(v) { return (v == null ? "—" : v.toFixed(2) + "%"); }

// -------- 初始化 --------
$(function () {
  initUser();
  initFilters();
  bindEvents();
  loadAll();
  window.addEventListener("resize", () => {
    Object.values(charts).forEach(c => c && c.resize());
  });
});

function initUser() {
  $.get("/api/auth/me").done(r => {
    if (r.code !== 0) { location.href = "/login"; return; }
    const u = r.data;
    $("#user-info").html(
      `<div><b>${u.username}</b></div>
       <div class="user-sub">${u.role === "admin" ? "校级管理员" : "学院负责人"} · ${u.dept_name || "—"}</div>`
    );
  });
}

function initFilters() {
  $.get("/api/ads/filters").done(r => {
    if (r.code !== 0) return;
    const d = r.data;
    d.years.forEach(y => $("#sel-year").append(`<option>${y}</option>`));
    $("#sel-year").val(Math.max(...d.years));
  });
}

function bindEvents() {
  $("#btn-refresh").on("click", loadAll);
  $("#sel-year").on("change", loadAll);
  $("#sel-dept").on("change", loadAll);
}

function logout() {
  $.post("/api/auth/logout").always(() => location.href = "/login");
}

function loadAll() {
  const year = $("#sel-year").val();
  const deptId = $("#sel-dept").val();

  loadKPI(year, deptId);
  loadFunnel();
  loadRetention();
  loadSalary();
  loadTurnover();
  loadPerf();
  loadPercentile();
}

// -------- KPI 卡 --------
function loadKPI(year, deptId) {
  $.get("/api/ads/kpi", { year, dept_id: deptId === "0" ? 0 : deptId }).done(r => {
    if (r.code !== 0) return;
    const t = r.data.total;
    if (!t) return;
    $("#kpi-headcount").text(fmtInt(t.headcount));
    $("#kpi-hire").text(fmtInt(t.hire_cnt));
    $("#kpi-quit").text(fmtInt(t.quit_cnt));
    $("#kpi-turnover").text(fmtPct(t.turnover_rate));
    $("#kpi-avgsal").text(fmtMoney(t.avg_salary));
    $("#kpi-payroll").text(fmtInt(Math.round(t.total_payroll / 10000)));
  });
}

// -------- 招聘漏斗（季度） --------
function loadFunnel() {
  $.get("/api/ads/funnel").done(r => {
    if (r.code !== 0) return;
    const data = r.data;
    if (!data.length) return;

    // 只取最新季度，展开展示漏斗
    const latest = data[data.length - 1];
    const nodes = [
      ["投递",     latest.applied_cnt],
      ["初筛通过", latest.screen_pass_cnt],
      ["一面通过", latest.first_pass_cnt],
      ["二面通过", latest.second_pass_cnt],
      ["终面通过", latest.final_pass_cnt],
      ["发 offer", latest.offer_sent_cnt],
      ["实际入职", latest.onboard_cnt],
    ];

    charts.funnel = charts.funnel || echarts.init(document.getElementById("chart-funnel"));
    charts.funnel.setOption({
      tooltip: { trigger: "item", formatter: p => `${p.name}<br/>人数：${p.value}` },
      legend: { data: nodes.map(n => n[0]), bottom: 0 },
      series: [{
        type: "funnel",
        left: "10%", right: "10%", top: 20, bottom: 40,
        minSize: 10, maxSize: "80%", gap: 2,
        label: { show: true, position: "inside", formatter: p => `${p.name}\n${p.value}` },
        data: nodes.map(n => ({ name: n[0], value: n[1] })),
        color: ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1"],
      }],
      title: { text: `${latest.quarter_str} 漏斗`, textStyle: { fontSize: 14 } },
    });
  });
}

// -------- Cohort 留存 --------
function loadRetention() {
  $.get("/api/ads/retention").done(r => {
    if (r.code !== 0) return;
    const data = r.data;
    if (!data.length) return;

    charts.retention = charts.retention || echarts.init(document.getElementById("chart-retention"));
    charts.retention.setOption({
      tooltip: { trigger: "axis" },
      legend: { data: ["M1", "M3", "M6", "M12"], top: 28 },
      grid: { left: 48, right: 24, top: 70, bottom: 60 },
      xAxis: {
        type: "category",
        data: data.map(d => d.cohort_month),
        axisLabel: { rotate: 30, fontSize: 10 },
      },
      yAxis: { type: "value", axisLabel: { formatter: "{value}%" } },
      series: [
        { name: "M1",  type: "line", smooth: true, data: data.map(d => d.M1_rate),  symbolSize: 6 },
        { name: "M3",  type: "line", smooth: true, data: data.map(d => d.M3_rate),  symbolSize: 6 },
        { name: "M6",  type: "line", smooth: true, data: data.map(d => d.M6_rate),  symbolSize: 6 },
        { name: "M12", type: "line", smooth: true, data: data.map(d => d.M12_rate), symbolSize: 6 },
      ],
    });
  });
}

// -------- 部门均薪 --------
function loadSalary() {
  $.get("/api/ads/salary", { year: $("#sel-year").val() }).done(r => {
    if (r.code !== 0) return;
    const data = r.data;
    if (!data.length) return;

    const names = data.map(d => d.dept_name);
    const avg   = data.map(d => +(d.avg_salary / 10000).toFixed(2));

    charts.salary = charts.salary || echarts.init(document.getElementById("chart-salary"));
    charts.salary.setOption({
      tooltip: { trigger: "axis", formatter: p => `${p[0].axisValue}<br/>人均：${p[0].value} 万` },
      grid: { left: 60, right: 24, top: 20, bottom: 60 },
      xAxis: { type: "category", data: names, axisLabel: { rotate: 25, fontSize: 11 } },
      yAxis: { type: "value", name: "万元" },
      series: [{
        type: "bar", data: avg, barMaxWidth: 36,
        itemStyle: { color: "#4e79a7", borderRadius: [4, 4, 0, 0] },
        label: { show: true, position: "top", formatter: "{c}" },
      }],
    });
  });
}

// -------- 离职率（年度 × 部门） --------
function loadTurnover() {
  $.get("/api/ads/kpi", { year: $("#sel-year").val() }).done(r => {
    if (r.code !== 0) return;
    const data = (r.data.depts || []).filter(d => d.headcount >= 20);
    if (!data.length) return;

    charts.turnover = charts.turnover || echarts.init(document.getElementById("chart-turnover"));
    charts.turnover.setOption({
      tooltip: { trigger: "axis" },
      grid: { left: 60, right: 24, top: 20, bottom: 60 },
      xAxis: { type: "category", data: data.map(d => d.dept_name), axisLabel: { rotate: 25, fontSize: 11 } },
      yAxis: { type: "value", name: "离职率 %" },
      series: [{
        type: "bar", data: data.map(d => d.turnover_rate), barMaxWidth: 36,
        itemStyle: {
          color: d => d.value >= 15 ? "#e15759" : d.value >= 12 ? "#f28e2b" : "#59a14f",
          borderRadius: [4, 4, 0, 0],
        },
        label: { show: true, position: "top", formatter: "{c}%" },
      }],
    });
  });
}

// -------- 绩效饼图 --------
function loadPerf() {
  $.get("/api/ads/performance", { year: $("#sel-year").val() }).done(r => {
    if (r.code !== 0) return;
    const data = r.data;
    if (!data.length) return;

    charts.perf = charts.perf || echarts.init(document.getElementById("chart-perf"));

    // 每个部门一个小饼图的 grid 布局太复杂，简化：把部门的 S/A/B/C/D 汇总一个总饼
    const sum = { S: 0, A: 0, B: 0, C: 0, D: 0 };
    data.forEach(d => { sum.S += d.s_cnt; sum.A += d.a_cnt; sum.B += d.b_cnt; sum.C += d.c_cnt; sum.D += d.d_cnt; });

    charts.perf.setOption({
      tooltip: { trigger: "item", formatter: p => `${p.name}<br/>${p.value} 人（${p.percent}%）` },
      legend: { bottom: 0 },
      series: [{
        type: "pie", radius: ["40%", "70%"], center: ["50%", "45%"],
        avoidLabelOverlap: true,
        label: { formatter: p => `${p.name}\n${p.value}` },
        data: [
          { name: "S 优秀",    value: sum.S, itemStyle: { color: "#59a14f" } },
          { name: "A 良好",    value: sum.A, itemStyle: { color: "#76b7b2" } },
          { name: "B 中等",    value: sum.B, itemStyle: { color: "#4e79a7" } },
          { name: "C 待改进",  value: sum.C, itemStyle: { color: "#f28e2b" } },
          { name: "D 不合格",  value: sum.D, itemStyle: { color: "#e15759" } },
        ].filter(d => d.value > 0),
      }],
    });
  });
}

// -------- 薪资分位（部门 × 分位数，堆叠柱 + 双轴） --------
function loadPercentile() {
  $.get("/api/ads/salary", { year: $("#sel-year").val() }).done(r => {
    if (r.code !== 0) return;
    const data = r.data;
    if (!data.length) return;

    charts.percentile = charts.percentile || echarts.init(document.getElementById("chart-percentile"));
    charts.percentile.setOption({
      tooltip: { trigger: "axis" },
      legend: { data: ["P25", "P50 中位", "P75", "P90"], top: 28 },
      grid: { left: 60, right: 24, top: 70, bottom: 60 },
      xAxis: { type: "category", data: data.map(d => d.dept_name), axisLabel: { rotate: 25, fontSize: 11 } },
      yAxis: { type: "value", name: "元/月" },
      series: [
        { name: "P25",       type: "bar", stack: "a", data: data.map(d => d.p25_salary),       barMaxWidth: 28 },
        { name: "P50 中位", type: "bar", stack: "a", data: data.map(d => d.median_salary - d.p25_salary),       barMaxWidth: 28 },
        { name: "P75",       type: "bar", stack: "a", data: data.map(d => d.p75_salary - d.median_salary), barMaxWidth: 28 },
        { name: "P90",       type: "bar", stack: "a", data: data.map(d => d.p90_salary - d.p75_salary),    barMaxWidth: 28 },
      ],
      color: ["#b07aa1", "#4e79a7", "#76b7b2", "#f28e2b"],
    });
  });
}
