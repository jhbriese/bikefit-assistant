// Bike types = profiles from the settings (Fitting → Metrics & target ranges).
// A fitting stores the key of its profile, which determines the target ranges.
import { t } from "./i18n.js";

// Types of version 1.0 without a profile of their own; old fittings may still use them
const OLD_KEYS = ["ebike", "other"];

export const bikeProfiles = (cfg) => cfg?.metrics?.profiles || [];

/** Profile of a fitting; the first one if the bike type is missing or unknown. */
export function profileFor(cfg, bikeType) {
  const list = bikeProfiles(cfg);
  return list.find((p) => p.key === bikeType) || list[0] || null;
}

export function bikeTypeLabel(cfg, key) {
  if (!key) return "";
  const p = bikeProfiles(cfg).find((x) => x.key === key);
  if (p) return p.label;
  return OLD_KEYS.includes(key) ? t(`bike.${key}`) : key;
}
