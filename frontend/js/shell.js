// Header: shop name and logo (also after changes in the settings).
import { session } from "./session.js";

export const APP_NAME = "BikeFit Assist";

/** No own logo uploaded? (empty or supplied logo from assets/) */
export function isDefaultLogo(shop) {
  return !shop?.logo || shop.logo.startsWith("assets/");
}

/** Logo URL; bg = background it is placed on ("dark" header, "light" report/sign-in). */
export function logoSrc(shop, bg = "light") {
  return isDefaultLogo(shop) ? `assets/logo-${bg}.png` : shop.logo;
}

// --------------------------------------------------------------- own logo
const toneCache = new Map();

/** Brightness of a logo: "light" (e.g. white), "dark" (e.g. black) or null (coloured/mixed). */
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
      // only useful for (partly) transparent logos – a logo with its own background stays as it is
      if (n && opaque < (d.length / 4) * 0.97) {
        const lum = sum / n;
        tone = lum > 200 ? "light" : lum < 55 ? "dark" : null;
      }
    } catch { /* e.g. SVG without a size – show it unchanged */ }
    toneCache.set(key, tone);
  }
  return toneCache.get(key);
}

/**
 * Adapt an own logo to the background: keep the aspect ratio (wide logos as a wordmark),
 * recolour white logos on light and dark logos on dark backgrounds.
 */
export function fitLogo(img, bg) {
  const apply = () => {
    if (!img.naturalWidth) return;
    img.classList.toggle("wide", img.naturalWidth / img.naturalHeight > 1.6);
    img.classList.remove("recolor-dark", "recolor-light");
    if (img.classList.contains("wordmark")) return;          // the supplied logo has its own variants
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

/** Reload a stylesheet (after changing theme.css/report.css). */
export function reloadStylesheet(name) {
  const link = document.querySelector(`link[href^="css/${name}"]`);
  if (link) link.href = `css/${name}?v=${Date.now()}`;
}
