// Lokalisierung. Texte stehen in de.js / en.js (gleiche Schlüssel).
// Weitere Sprache: Datei anlegen (z. B. fr.js), unten in DICTS und LANGUAGES eintragen.
import de from "./de.js";
import en from "./en.js";

const DICTS = { de, en };
export const LANGUAGES = { de: "Deutsch", en: "English" };
const LOCALES = { de: "de-DE", en: "en-GB" };
const STORE_KEY = "bikefit.lang";

let lang = "de";

/** Sprache festlegen: gespeicherte Wahl > Vorgabe des Shops > Browsersprache. */
export function initLang(shopDefault) {
  let stored = null;
  try { stored = localStorage.getItem(STORE_KEY); } catch { /* privat */ }
  const browser = (navigator.language || "").slice(0, 2);
  lang = [stored, shopDefault, browser, "de"].find((l) => l && DICTS[l]);
  document.documentElement.lang = lang;
  return lang;
}

export function getLang() { return lang; }
export function locale() { return LOCALES[lang] || "de-DE"; }

/** Sprache wechseln und Seite neu aufbauen. */
export function setLang(l) {
  if (!DICTS[l]) return;
  try { localStorage.setItem(STORE_KEY, l); } catch { /* privat */ }
  location.reload();
}

/** Übersetzen: t("key", {name: "x"}) ersetzt {name}. */
export function t(key, params) {
  let s = DICTS[lang]?.[key] ?? DICTS.de[key] ?? key;
  if (params) s = s.replace(/\{(\w+)\}/g, (m, k) => (params[k] ?? m));
  return s;
}

/** Text aus der Konfiguration: "Text" oder {de: "...", en: "..."}. */
export function tl(v) {
  if (v == null) return "";
  if (typeof v === "string") return v;
  return v[lang] || v.de || v.en || Object.values(v)[0] || "";
}
