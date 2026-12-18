// Radtypen = Profile aus der Konfiguration (Einstellungen → Fitting → Kennwerte & Zielbereiche).
// Ein Fitting speichert den Schlüssel des Profils; daraus ergeben sich die Zielbereiche.
import { t, tl } from "./index.js";

// ältere Datensätze: deutscher Text bzw. frühere feste Schlüssel
const LEGACY = {
  "Rennrad": "road", "Gravel": "gravel", "Mountainbike": "mtb", "Triathlon / Zeitfahren": "tt",
  "Trekking / City": "trekking", "E-Bike": "ebike", "Sonstiges": "other",
};
const ALIAS = { road: "road_endurance" };
const OLD_KEYS = ["road", "gravel", "mtb", "tt", "trekking", "ebike", "other"];

export const bikeProfiles = (cfg) => cfg?.metrics?.profiles || [];

/** Gespeicherten Wert auf einen Profil-Schlüssel abbilden (alte Werte werden übersetzt). */
export function bikeTypeKey(v) {
  const k = LEGACY[v] ?? v ?? "";
  return ALIAS[k] ?? k;
}

/** Profil eines Fittings; ohne (bekannten) Radtyp das erste Profil als Standard. */
export function profileFor(cfg, bikeType) {
  const list = bikeProfiles(cfg);
  const k = bikeTypeKey(bikeType);
  return list.find((p) => p.key === k) || list[0] || null;
}

export function bikeTypeLabel(cfg, v) {
  const k = bikeTypeKey(v);
  if (!k) return "";
  const p = bikeProfiles(cfg).find((x) => x.key === k);
  if (p) return tl(p.label);
  return OLD_KEYS.includes(k) ? t(`bike.${k}`) : v;
}
