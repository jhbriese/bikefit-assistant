// Radtypen: gespeichert wird der Schlüssel, angezeigt die Übersetzung.
import { t } from "./index.js";

export const BIKE_TYPES = ["", "road", "gravel", "mtb", "tt", "trekking", "ebike", "other"];

// ältere Datensätze speicherten den deutschen Text
const LEGACY = {
  "Rennrad": "road", "Gravel": "gravel", "Mountainbike": "mtb", "Triathlon / Zeitfahren": "tt",
  "Trekking / City": "trekking", "E-Bike": "ebike", "Sonstiges": "other",
};

export const bikeTypeKey = (v) => LEGACY[v] ?? v ?? "";
export const bikeTypeLabel = (v) => {
  const k = bikeTypeKey(v);
  return k && BIKE_TYPES.includes(k) ? t(`bike.${k}`) : (v || "");
};
