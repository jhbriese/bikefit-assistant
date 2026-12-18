// Kopfzeile: Shop-Name und Logo (auch nach Änderung in den Einstellungen).
import { session } from "./session.js";

export const APP_NAME = "BikeFit Assist";

/** Kein eigenes Logo hochgeladen? (leer oder mitgeliefertes Logo aus assets/) */
export function isDefaultLogo(shop) {
  return !shop?.logo || shop.logo.startsWith("assets/");
}

/** Logo-URL; bg = Hintergrund, auf dem es steht ("dark" Kopfzeile, "light" Bericht/Anmeldung). */
export function logoSrc(shop, bg = "light") {
  return isDefaultLogo(shop) ? `assets/logo-${bg}.png` : shop.logo;
}

// --------------------------------------------------------------- eigenes Logo
const toneCache = new Map();

/** Helligkeit eines Logos: "light" (z. B. weiß), "dark" (z. B. schwarz) oder null (farbig/gemischt). */
function logoTone(img) {
  const key = img.currentSrc || img.src;
  if (!toneCache.has(key)) {
    let tone = null;
    try {
      const w = 96, hgt = Math.max(1, Math.round(96 * img.naturalHeight / img.naturalWidth));
      const cv = Object.assign(document.createElement("canvas"), { width: w, height: hgt });
      const ctx = cv.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(img, 0, 0, w, hgt);
      const d = ctx.getImageData(0, 0, w, hgt).data;
      let sum = 0, n = 0, opaque = 0;
      for (let i = 0; i < d.length; i += 4) {
        if (d[i + 3] < 128) continue;
        opaque++;
        sum += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
        n++;
      }
      // nur bei (teil)transparenten Logos sinnvoll – ein Logo mit eigenem Hintergrund bleibt wie es ist
      if (n && opaque < (d.length / 4) * 0.97) {
        const lum = sum / n;
        tone = lum > 200 ? "light" : lum < 55 ? "dark" : null;
      }
    } catch { /* z. B. SVG ohne Größe – dann unverändert anzeigen */ }
    toneCache.set(key, tone);
  }
  return toneCache.get(key);
}

/**
 * Eigenes Logo an den Hintergrund anpassen: Seitenverhältnis behalten (breite Logos als Schriftzug),
 * weiße Logos auf hellem bzw. dunkle Logos auf dunklem Grund einfarbig umfärben.
 */
export function fitLogo(img, bg) {
  const apply = () => {
    if (!img.naturalWidth) return;
    img.classList.toggle("wide", img.naturalWidth / img.naturalHeight > 1.6);
    img.classList.remove("recolor-dark", "recolor-light");
    if (img.classList.contains("wordmark")) return;          // mitgeliefertes Logo hat eigene Varianten
    const tone = logoTone(img);
    if (tone === "light" && bg === "light") img.classList.add("recolor-dark");
    if (tone === "dark" && bg === "dark") img.classList.add("recolor-light");
  };
  img.addEventListener("load", apply);
  if (img.complete) apply();
  return img;
}

export function applyShop(shop) {
  session.shop = shop;
  const custom = !isDefaultLogo(shop);
  const logo = document.getElementById("shop-logo");
  logo.classList.toggle("wordmark", !custom);
  if (!logo.dataset.fitted) { fitLogo(logo, "dark"); logo.dataset.fitted = "1"; }
  logo.src = logoSrc(shop, "dark");
  const title = document.getElementById("brand-title");
  title.textContent = shop.name || "";
  title.hidden = !custom;
  document.getElementById("shop-name").textContent = custom ? APP_NAME : (shop.name || "");
  document.title = shop.name ? `${APP_NAME} · ${shop.name}` : APP_NAME;
}

/** Stylesheet neu laden (nach Änderung von theme.css/report.css). */
export function reloadStylesheet(name) {
  const link = document.querySelector(`link[href^="css/${name}"]`);
  if (link) link.href = `css/${name}?v=${Date.now()}`;
}
