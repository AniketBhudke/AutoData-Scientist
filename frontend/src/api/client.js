// Thin fetch wrapper. The JWT is kept in localStorage; a 401 anywhere logs the user out.
const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
const KEY = "ip_token";

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === "string" ? detail : JSON.stringify(detail));
    this.status = status;
    this.detail = detail;
  }
}

export const getToken = () => localStorage.getItem(KEY);
export const setToken = (t) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY));
let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => (onUnauthorized = fn);

function friendly(detail) {
  if (Array.isArray(detail)) return detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
  return detail;
}

async function request(method, path, { json, form, params, blob } = {}) {
  const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")).toString() : "";
  const headers = {};
  const tok = getToken();
  if (tok) headers.Authorization = `Bearer ${tok}`;
  let body;
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  if (form) body = form;
  let res;
  try {
    res = await fetch(`${BASE}${path}${qs}`, { method, headers, body });
  } catch {
    const message = import.meta.env.DEV
      ? "Cannot reach the backend. Check that it is running on port 8000."
      : "Cannot reach the API. Check that VITE_API_URL points to your Render backend and CORS_ORIGINS includes this site's Vercel URL.";
    throw new ApiError(0, message);
  }
  if (res.status === 401 && tok && !path.startsWith("/api/auth/login")) { setToken(null); onUnauthorized(); }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = friendly((await res.json()).detail ?? detail); } catch { /* not json */ }
    throw new ApiError(res.status, detail);
  }
  if (blob) return res.blob();
  const ct = res.headers.get("content-type") || "";
  return ct.includes("json") ? res.json() : res.text();
}

export const api = {
  get: (p, params) => request("GET", p, { params }),
  post: (p, json, params) => request("POST", p, { json: json ?? {}, params }),
  patch: (p, json) => request("PATCH", p, { json }),
  del: (p) => request("DELETE", p),
  upload: (p, file, fields = {}) => {
    const form = new FormData();
    form.append("file", file);
    Object.entries(fields).forEach(([k, v]) => v !== undefined && v !== null && form.append(k, v));
    return request("POST", p, { form });
  },
  download: (p) => request("GET", p, { blob: true }),
};
