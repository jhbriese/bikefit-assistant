// Dünne Hülle um die REST-API des Servers.

async function request(method, url, body) {
  const opts = { method, headers: {} };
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
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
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
    return () => (p ??= request("GET", "/api/config").catch((e) => { p = null; throw e; }));
  })(),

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
      xhr.onload = () => {
        if (xhr.status < 300) return resolve(JSON.parse(xhr.responseText));
        if (xhr.status === 401) window.dispatchEvent(new CustomEvent("auth:required"));
        if (xhr.status === 413) return reject(new Error("Datei zu groß – Upload-Limit des Proxys erhöhen (client_max_body_size)"));
        let msg = xhr.statusText || `Fehler ${xhr.status}`;
        try { msg = JSON.parse(xhr.responseText).detail || msg; } catch { /* z. B. HTML-Fehlerseite des Proxys */ }
        reject(new Error(msg));
      };
      xhr.onerror = () => reject(new Error("Netzwerkfehler beim Hochladen"));
      xhr.send(fd);
    });
  },
};
