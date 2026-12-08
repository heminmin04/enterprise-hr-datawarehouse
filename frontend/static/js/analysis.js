/**
 * 多维分析：交叉表渲染（含热力底色）、薪资统计、下钻、导出
 */
let lastCross = null;

async function loadUser() {
  const res = await api("/api/auth/me");
  if (res.code !== 0) { window.location.href = "/login"; return null; }
  const u = res.data;
  const roleText = u.role === "admin" ? "校级管理员" : "学院负责人";
  document.getElementById("userInfo").textContent = `${u.real_name || u.username}（${roleText}）`;
  document.getElementById("scopeNote").textContent =
    u.role === "admin" ? "数据范围：全校" : `数据范围：${u.college_name}`;
  return u;
}

/* 把人数映射成从浅到深的蓝底 */
function heatStyle(value, max) {
  if (!max || !value) return "";
  const ratio = value / max;
  const alpha = (0.08 + ratio * 0.55).toFixed(2);
  return `background: rgba(31,111,235,${alpha});`;
}

function renderCross(data) {
  lastCross = data;
  const max = Math.max(...data.matrix.flat(), 1);
  const t = document.getElementById("crossTable");
  document.getElementById("crossTitle").textContent =
    `${data.dim1_label} × ${data.dim2_label} 交叉分析（总计 ${data.grand_total.toLocaleString()} 人）`;

  let html = "<thead><tr><th>" + data.dim1_label + " \\ " + data.dim2_label + "</th>";
  data.col_names.forEach(c => { html += `<th>${c}</th>`; });
  html += "<th class='total-col'>合计</th></tr></thead><tbody>";

  data.row_names.forEach((r, i) => {
    html += "<tr>";
    // 只有"专业"行可下钻
    const label = data.dim1 === "major"
      ? `<span class="link-name" onclick="drill('${r}')">${r}</span>`
      : r;
    html += `<td>${label}</td>`;
    data.matrix[i].forEach((v, j) => {
      html += `<td style="${heatStyle(v, max)}">${v || "-"}</td>`;
    });
    html += `<td class="total-col">${data.row_totals[i]}</td></tr>`;
  });

  html += "<tr><td>合计</td>";
  data.col_totals.forEach(v => { html += `<td class="total-col">${v}</td>`; });
  html += `<td class="total-col">${data.grand_total}</td></tr></tbody>`;
  t.innerHTML = html;
}

function renderSalary(data) {
  document.getElementById("salaryTitle").textContent = `按${data.dim_label}统计薪资与满意度`;
  let html = "<thead><tr><th>" + data.dim_label + "</th><th>样本数</th><th>平均薪资</th>" +
    "<th>最低</th><th>最高</th><th>平均满意度</th></tr></thead><tbody>";
  data.rows.forEach(r => {
    html += `<tr><td>${r.name}</td><td>${r.total}</td><td>${r.avg_salary.toLocaleString()}</td>` +
      `<td>${r.min_salary}</td><td>${r.max_salary}</td><td>${r.avg_sat}</td></tr>`;
  });
  html += "</tbody>";
  document.getElementById("salaryTable").innerHTML = html;
}

async function drill(major) {
  const res = await api("/api/analysis/drill?major=" + encodeURIComponent(major));
  if (res.code !== 0) { alert(res.msg); return; }
  const d = res.data;
  const s = d.summary;

  document.getElementById("drillCard").style.display = "block";
  document.getElementById("drillTitle").textContent = `${d.major} · 下钻明细`;
  document.getElementById("drillSummary").textContent =
    `样本 ${s.total} 人 ｜ 已落实 ${s.employed} 人（${s.emp_rate}%）｜ ` +
    `平均期望薪资 ${s.avg_salary} 元 ｜ 平均满意度 ${s.avg_sat}`;

  let html = "<thead><tr><th>学号</th><th>性别</th><th>学历</th><th>去向</th>" +
    "<th>行业</th><th>期望薪资</th><th>城市</th><th>满意度</th><th>实习</th></tr></thead><tbody>";
  d.samples.forEach(x => {
    html += `<tr><td>${x.graduate_id}</td><td>${x.gender}</td><td>${x.education}</td>` +
      `<td>${x.destination}</td><td>${x.industry}</td><td>${x.expect_salary}</td>` +
      `<td>${x.city}</td><td>${x.satisfaction}</td><td>${x.has_internship}</td></tr>`;
  });
  html += "</tbody>";
  document.getElementById("drillTable").innerHTML = html;
  document.getElementById("drillCard").scrollIntoView({ behavior: "smooth" });
}

async function loadAll() {
  const d1 = document.getElementById("dim1").value;
  const d2 = document.getElementById("dim2").value;
  if (d1 === d2) { alert("两个维度不能相同"); return; }

  const cross = await api(`/api/analysis/cross?dim1=${d1}&dim2=${d2}`);
  if (cross.code === 0) renderCross(cross.data); else alert(cross.msg);

  const sal = await api(`/api/analysis/salary?dim=${d1}`);
  if (sal.code === 0) renderSalary(sal.data); else alert(sal.msg);
}

(async () => {
  const user = await loadUser();
  if (!user) return;

  document.getElementById("queryBtn").addEventListener("click", loadAll);
  document.getElementById("exportBtn").addEventListener("click", () => {
    const d1 = document.getElementById("dim1").value;
    const d2 = document.getElementById("dim2").value;
    window.location.href = `/api/analysis/export?dim1=${d1}&dim2=${d2}`;
  });
  document.getElementById("logoutBtn").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });

  await loadAll();
})();
