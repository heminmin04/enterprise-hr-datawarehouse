/**
 * 公共请求封装：统一处理 {code,msg,data}
 * 所有页面都用 api()，避免每个页面重复写 fetch 和错误处理。
 */
async function api(url, options = {}) {
  const opt = Object.assign({ headers: {} }, options);
  if (opt.body && typeof opt.body !== "string") {
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(opt.body);
  }
  try {
    const res = await fetch(url, opt);
    const data = await res.json();
    return data;
  } catch (err) {
    return { code: -1, msg: "网络异常，请检查服务是否启动", data: null };
  }
}

function showMsg(el, text, type = "error") {
  if (!el) return;
  el.textContent = text;
  el.className = "msg show " + type;
}

function hideMsg(el) {
  if (!el) return;
  el.className = "msg";
  el.textContent = "";
}

function setLoading(btn, loading, text = "提交中...") {
  if (!btn) return;
  if (loading) {
    btn.dataset.origin = btn.textContent;
    btn.textContent = text;
    btn.disabled = true;
  } else {
    btn.textContent = btn.dataset.origin || btn.textContent;
    btn.disabled = false;
  }
}
