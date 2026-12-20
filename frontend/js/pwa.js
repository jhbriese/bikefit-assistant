// Installation as an app (iPad/iPhone: home screen, Windows/Android: Chrome/Edge).
// The service worker is deliberately simple: no caching of the app (data is always current),
// just a friendly message when the server is unreachable.

let deferredPrompt = null;
const listeners = new Set();

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();           // offer our own button instead of the mini info bar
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

/** Is the page already running as an installed app? */
export const isStandalone = () =>
  window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;

/** iPhone/iPad (including iPadOS, which pretends to be a Mac) */
export const isIOS = () =>
  /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

/**
 * How can the app be installed?
 *  "installed"  already running as an app
 *  "prompt"     the browser offers installation (Chrome/Edge) -> install()
 *  "ios"        Safari: Share -> Add to Home Screen
 *  "insecure"   only possible over HTTPS
 *  "manual"     browser menu (e.g. Chrome while the page is still checking the requirements)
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
