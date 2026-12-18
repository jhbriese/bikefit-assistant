// Kopfzeile: Shop-Name und Logo (auch nach Änderung in den Einstellungen).
import { session } from "./session.js";

export function applyShop(shop) {
  session.shop = shop;
  document.getElementById("shop-name").textContent = shop.name || "";
  document.getElementById("shop-logo").src = shop.logo || "assets/logo.svg";
  document.title = `Bike-Fitting · ${shop.name || ""}`;
}

/** Stylesheet neu laden (nach Änderung von theme.css/report.css). */
export function reloadStylesheet(name) {
  const link = document.querySelector(`link[href^="css/${name}"]`);
  if (link) link.href = `css/${name}?v=${Date.now()}`;
}
