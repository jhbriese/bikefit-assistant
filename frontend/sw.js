// Service worker: makes the web app installable. It does not cache the app, it only shows
// a message when the server (e.g. the PC in the shop) is unreachable. The page stores the
// translated texts for it (js/i18n.js); English is used until then.
const FALLBACK = {
  lang: "en",
  title: "Server not reachable",
  text: "Please check that the BikeFit server is running and this device is on the right network.",
  retry: "Try again",
};

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

const page = (x) => `<!doctype html><html lang="${esc(x.lang)}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>BikeFit Assist</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
font-family:system-ui,-apple-system,sans-serif;background:#14181f;color:#fff;text-align:center;padding:2rem}
button{margin-top:1.2rem;font:inherit;font-weight:600;padding:.7rem 1.4rem;border:0;border-radius:10px;
background:#0f9d8f;color:#fff}p{opacity:.75;max-width:32rem}</style></head><body><div>
<h1>${esc(x.title)}</h1><p>${esc(x.text)}</p>
<button onclick="location.reload()">${esc(x.retry)}</button></div></body></html>`;

async function offlinePage() {
  let texts = FALLBACK;
  try {
    const hit = await (await caches.open("bikefit-offline")).match("/offline-texts");
    if (hit) texts = { ...FALLBACK, ...(await hit.json()) };
  } catch { /* use fallback */ }
  return new Response(page(texts), { headers: { "Content-Type": "text/html; charset=utf-8" } });
}

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (e) => {
  if (e.request.mode !== "navigate") return;   // API, videos etc. go straight to the network
  e.respondWith(fetch(e.request).catch(offlinePage));
});
