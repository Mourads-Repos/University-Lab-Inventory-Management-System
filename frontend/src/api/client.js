const TOKEN_KEY = "usi_bs_token";

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export function todayLocalIso(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export async function apiRequest(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const isFormData = options.body instanceof FormData;
  if (options.body && !isFormData && typeof options.body !== "string") {
    headers["Content-Type"] = "application/json";
    options = { ...options, body: JSON.stringify(options.body) };
  }

  const res = await fetch(path, { ...options, headers });

  if (options.rawResponse) {
    if (!res.ok) {
      let msg = "Request failed";
      try {
        const j = await res.json();
        msg = typeof j.detail === "string" ? j.detail : j.detail?.message || msg;
      } catch {}
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    return res;
  }

  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();

  if (!res.ok) {
    if (res.status === 401 && path !== "/api/auth/login" && token) {
      setToken(null);
      window.dispatchEvent(new Event("usi_bs_unauthorized"));
    }
    const detail = data?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail?.message
        ? `${detail.message}${detail.blockers ? ": " + detail.blockers.join(", ") : ""}`
        : Array.isArray(detail)
        ? detail.map((d) => `${d.loc?.slice(-1)[0] || "field"}: ${d.msg}`).join("; ")
        : "An unexpected error occurred.";
    const err = new Error(message);
    err.status = res.status;
    err.detail = detail;
    throw err;
  }
  return data;
}

export async function downloadCsv(path, filename) {
  const res = await apiRequest(path, { rawResponse: true });
  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}
