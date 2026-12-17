// Dünne Hülle um die REST-API des Servers.

async function request(method, url, body) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch { /* ignore */ }
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return res.json();
}

export const api = {
  get: (url) => request("GET", url),
  post: (url, body) => request("POST", url, body ?? {}),
  put: (url, body) => request("PUT", url, body),
  del: (url) => request("DELETE", url),

  config: (() => { let p; return () => (p ??= request("GET", "/api/config")); })(),

  /** Video hochladen mit Fortschrittsanzeige (0..1). */
  upload(fittingId, file, { label = "", notes = "" } = {}, onProgress = () => {}) {
    return new Promise((resolve, reject) => {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("label", label);
      fd.append("notes", notes);
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/fittings/${fittingId}/videos`);
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      xhr.onload = () => (xhr.status < 300 ? resolve(JSON.parse(xhr.responseText))
                                            : reject(new Error(xhr.responseText || xhr.statusText)));
      xhr.onerror = () => reject(new Error("Netzwerkfehler beim Hochladen"));
      xhr.send(fd);
    });
  },
};
