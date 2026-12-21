// Thin wrapper around the server's REST API.
import { getLang, t } from "./i18n.js";

async function request(method, url, body) {
  const opts = { method, headers: { "X-Lang": getLang() } };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    window.dispatchEvent(new CustomEvent("auth:required"));
  }
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch { /* ignore */ }
    throw Object.assign(new Error(typeof msg === "string" ? msg : JSON.stringify(msg)), { status: res.status });
  }
  return res.json();
}

export const api = {
  get: (url) => request("GET", url),
  post: (url, body) => request("POST", url, body ?? {}),
  put: (url, body) => request("PUT", url, body),
  del: (url) => request("DELETE", url),

  config: (() => {
    let p;
    const get = () => (p ??= request("GET", "/api/config").catch((e) => { p = null; throw e; }));
    get.invalidate = () => { p = null; };
    return get;
  })(),

  /** Upload a file (multipart) without progress. */
  async uploadFile(url, file) {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(url, { method: "POST", body: fd, headers: { "X-Lang": getLang() } });
    if (!res.ok) {
      let msg = res.statusText;
      try { msg = (await res.json()).detail || msg; } catch { /* ignore */ }
      throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    }
    return res.json();
  },

  /** Upload a video with progress (0..1). */
  upload(fittingId, file, { label = "", notes = "", view = "side" } = {}, onProgress = () => {}) {
    return new Promise((resolve, reject) => {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("label", label);
      fd.append("notes", notes);
      fd.append("view", view);
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/fittings/${fittingId}/videos`);
      xhr.setRequestHeader("X-Lang", getLang());
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      xhr.onload = () => {
        if (xhr.status < 300) return resolve(JSON.parse(xhr.responseText));
        if (xhr.status === 401) window.dispatchEvent(new CustomEvent("auth:required"));
        if (xhr.status === 413) return reject(new Error(t("upload.tooLarge")));
        let msg = xhr.statusText || t("common.errorCode", { code: xhr.status });
        try { msg = JSON.parse(xhr.responseText).detail || msg; } catch { /* e.g. HTML error page of the proxy */ }
        reject(new Error(msg));
      };
      xhr.onerror = () => reject(new Error(t("upload.network")));
      xhr.send(fd);
    });
  },
};
