// Service Worker: macht die Web-App installierbar. Speichert nichts zwischen –
// zeigt nur eine Meldung, wenn der Server (z. B. der PC im Laden) nicht erreichbar ist.
const OFFLINE = `<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>BikeFit Assist</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
font-family:system-ui,-apple-system,sans-serif;background:#14181f;color:#fff;text-align:center;padding:2rem}
button{margin-top:1.2rem;font:inherit;font-weight:600;padding:.7rem 1.4rem;border:0;border-radius:10px;
background:#0f9d8f;color:#fff}p{opacity:.75;max-width:32rem}</style></head><body><div>
<h1>Server nicht erreichbar</h1><p>Bitte prüfe, ob der BikeFit-Server läuft und das Gerät im richtigen WLAN ist.</p>
<p lang="en">Server not reachable – please check that the BikeFit server is running and this device is on the right network.</p>
<button onclick="location.reload()">Erneut versuchen / Retry</button></div></body></html>`;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (e) => {
  if (e.request.mode !== "navigate") return;   // API, Videos usw. gehen direkt ans Netz
  e.respondWith(fetch(e.request).catch(() =>
    new Response(OFFLINE, { headers: { "Content-Type": "text/html; charset=utf-8" } })));
});
