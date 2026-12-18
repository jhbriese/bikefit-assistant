// Installation als App (iPad/iPhone: Home-Bildschirm, Windows/Android: Chrome/Edge).
// Der Service Worker ist bewusst schlicht: keine Zwischenspeicherung (Daten sind immer aktuell),
// nur eine freundliche Meldung, wenn der Server nicht erreichbar ist.

let deferredPrompt = null;
const listeners = new Set();

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();           // eigenen Knopf anbieten statt Mini-Infoleiste
  deferredPrompt = e;
  listeners.forEach((fn) => fn());
});
window.addEventListener("appinstalled", () => {
  deferredPrompt = null;
  listeners.forEach((fn) => fn());
});

export function registerServiceWorker() {
  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}

/** Läuft die Seite bereits als installierte App? */
export const isStandalone = () =>
  window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;

/** iPhone/iPad (auch iPadOS, das sich als Mac ausgibt) */
export const isIOS = () =>
  /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

/**
 * Wie kann installiert werden?
 *  "installed"  läuft schon als App
 *  "prompt"     Browser bietet Installation an (Chrome/Edge) -> install()
 *  "ios"        Safari: Teilen -> Zum Home-Bildschirm
 *  "insecure"   nur über HTTPS möglich
 *  "manual"     Browser-Menü (z. B. Chrome, wenn die Seite die Bedingungen noch prüft)
 */
export function installState() {
  if (isStandalone()) return "installed";
  if (deferredPrompt) return "prompt";
  if (isIOS()) return "ios";
  if (!window.isSecureContext) return "insecure";
  return "manual";
}

export async function install() {
  if (!deferredPrompt) return false;
  deferredPrompt.prompt();
  const { outcome } = await deferredPrompt.userChoice;
  deferredPrompt = null;
  listeners.forEach((fn) => fn());
  return outcome === "accepted";
}

export function onInstallChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
