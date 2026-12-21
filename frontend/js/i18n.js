// Localisation. The server supplies the texts of a language pack (locales/*.po);
// the code only refers to message keys.
const STORE_KEY = "bikefit.lang";
const CACHE_KEY = "bikefit.texts";      // last texts, used while the server is unreachable
export const OFFLINE_CACHE = "bikefit-offline";

let current = { code: "en", locale: "en-GB", messages: {} };
let languages = [];

const read = (key) => { try { return localStorage.getItem(key); } catch { return null; } };
const write = (key, v) => { try { localStorage.setItem(key, v); } catch { /* private mode */ } };

function findLanguage(code) {
  if (!code) return undefined;
  const c = code.toLowerCase();
  return languages.find((l) => l.code.toLowerCase() === c) || languages.find((l) => l.code === c.split("-")[0]);
}

/** Choose the language (requested > saved choice > default of the shop > browser) and load its texts. */
export async function initLang(status, requested = null) {
  languages = status?.languages || [];
  const lang = findLanguage(requested) || findLanguage(read(STORE_KEY)) || findLanguage(status?.language)
    || findLanguage(navigator.language) || findLanguage("en");
  if (lang) {
    current.code = lang.code;
    await loadTexts();
  } else {
    try { current = JSON.parse(read(CACHE_KEY)) || current; } catch { /* invalid cache */ }
  }
  document.documentElement.lang = current.code;
}

/** Load the texts of the current language (again). */
export async function loadTexts() {
  try {
    const res = await fetch(`/api/i18n/${encodeURIComponent(current.code)}`);
    if (!res.ok) throw new Error(res.statusText);
    current = await res.json();
    write(CACHE_KEY, JSON.stringify(current));
    storeOfflineTexts();
  } catch (e) {
    console.error("Language pack could not be loaded", e);
    try { current = JSON.parse(read(CACHE_KEY)) || current; } catch { /* invalid cache */ }
  }
}

/** Texts for the offline page of the service worker (sw.js). */
function storeOfflineTexts() {
  if (!("caches" in window)) return;
  const texts = { lang: current.code, title: t("offline.title"), text: t("offline.text"), retry: t("offline.retry") };
  caches.open(OFFLINE_CACHE).then((c) => c.put("/offline-texts", new Response(JSON.stringify(texts)))).catch(() => {});
}

export const getLanguages = () => languages;
export const setLanguages = (list) => { languages = list; };
export const getLang = () => current.code;
export const getLangName = () => languages.find((l) => l.code === current.code)?.name || current.code;

/** Locale for dates and numbers; falls back if the browser does not know it. */
export function locale() {
  try {
    return Intl.getCanonicalLocales(current.locale)[0] || "en-GB";
  } catch {
    return "en-GB";
  }
}

/** Switch the language and rebuild the page. */
export function setLang(code) {
  write(STORE_KEY, code);
  location.reload();
}

/** Translate: t("key", {name: "x"}) replaces {name}. */
export function t(key, params) {
  const s = current.messages[key] ?? key;
  return params ? s.replace(/\{(\w+)\}/g, (m, k) => params[k] ?? m) : s;
}
