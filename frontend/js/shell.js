// Kopfzeile: Shop-Name und Logo (auch nach Änderung in den Einstellungen).
import { session } from "./session.js";

export const APP_NAME = "BikeFit Assistant";

/** Kein eigenes Logo hochgeladen? (leer oder mitgeliefertes Logo aus assets/) */
export function isDefaultLogo(shop) {
  return !shop?.logo || shop.logo.startsWith("assets/");
}

/** Logo-URL; bg = Hintergrund, auf dem es steht ("dark" Kopfzeile, "light" Bericht/Anmeldung). */
export function logoSrc(shop, bg = "light") {
  return isDefaultLogo(shop) ? `assets/logo-${bg}.png` : shop.logo;
}

export function applyShop(shop) {
  session.shop = shop;
  const custom = !isDefaultLogo(shop);
  const logo = document.getElementById("shop-logo");
  logo.src = logoSrc(shop, "dark");
  logo.classList.toggle("wordmark", !custom);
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
