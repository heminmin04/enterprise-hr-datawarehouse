/**
 * 数据管理：上传 CSV、展示导入结果、刷新导入记录
 */
async function loadUser() {
  const res = await api("/api/auth/me");
  if (res.code !== 0) { window.location.href = "/login"; return null; }
  const u = res.data;
  const roleText = u.role === "admin" ? "校级管理员" : "学院负责人";
  document.getElementById("userInfo").textContent = `${u.real_name || u.username}（${roleText}）`;
  if (u.role !== "admin") {
    alert("数据管理仅校级管理员可用");
    window.location.href = "/dashboard";
    return null;
  }
  return u;
}

async function loadOverview() {
  const res = await api("/api/data/overview");
  if (res.code === 0 && res.data) {
    const d = res.data;
    document.getElementById("datasetInfo").textContent =
      `当前明细数据 ${Number(d.total).toLocaleString()} 行 ｜ 最早入库 ${d.first_at || "-"} ｜ 最近入库 ${d.last_at || "-"}`;
  }
}

async function loadLogs() {
  const res = await api("/api/data/imports");
  const t = document.getElementById("logTable");
  if (res.code !== 0) { t.innerHTML = `<tbody><tr><td>${res.msg}</td></tr></tbody>`; return; }
  let html = "<thead><tr><th>ID</th><th>文件名</th><th>类型</th><th>总行数</th>" +
    "<th>成功</th><th>跳过/失败</th><th>状态</th><th>时间</th></tr></thead><tbody>";
  res.data.forEach(r => {
    const statusText = r.status === "success" ? "成功" : (r.status === "failed" ? "失败" : r.status);
    html += `<tr><td>${r.id}</td><td>${r.file_name}</td><td>${r.data_type}</td>` +
      `<td>${r.total_rows}</td><td>${r.success_rows}</td><td>${r.fail_rows}</td>` +
      `<td>${statusText}</td><td>${r.created_at}</td></tr>`;
  });
  html += "</tbody>";
  t.innerHTML = html;
}

document.getElementById("uploadBtn").addEventListener("click", async () => {
  const input = document.getElementById("fileInput");
  const msg = document.getElementById("msg");
  if (!input.files.length) { showMsg(msg, "请先选择 CSV 文件"); return; }

  const btn = document.getElementById("uploadBtn");
  const fd = new FormData();
  fd.append("file", input.files[0]);

  setLoading(btn, true, "导入中...");
  hideMsg(msg);
  const res = await api("/api/data/upload", { method: "POST", body: fd });
  setLoading(btn, false);

  if (res.code === 0) {
    showMsg(msg, res.msg, "success");
    const d = res.data;
    const box = document.getElementById("result");
    box.style.display = "block";
    document.getElementById("resultTable").innerHTML =
      "<thead><tr><th>项目</th><th>数值</th></tr></thead><tbody>" +
      `<tr><td>文件编码</td><td>${d.encoding}</td></tr>` +
      `<tr><td>原始行数</td><td>${d.stats.raw}</td></tr>` +
      `<tr><td>有效行数</td><td>${d.stats.valid}</td></tr>` +
      `<tr><td>去重</td><td>${d.stats.dup}</td></tr>` +
      `<tr><td>缺失丢弃</td><td>${d.stats.null}</td></tr>` +
      `<tr><td>枚举异常</td><td>${d.stats.enum}</td></tr>` +
      `<tr><td>数值异常</td><td>${d.stats.outlier}</td></tr>` +
      `<tr><td>新增入库</td><td>${d.inserted}</td></tr>` +
      `<tr><td>跳过重复</td><td>${d.skipped}</td></tr></tbody>`;
    loadOverview();
    loadLogs();
  } else {
    showMsg(msg, res.msg || "导入失败");
  }
});

document.getElementById("logoutBtn").addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST" });
  window.location.href = "/login";
});

(async () => {
  const u = await loadUser();
  if (!u) return;
  await loadOverview();
  await loadLogs();
})();
