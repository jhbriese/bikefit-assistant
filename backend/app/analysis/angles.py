"""Winkelberechnung, Glättung und Erkennung der Kurbelumdrehungen.

Alle Winkel werden in Pixelkoordinaten berechnet (Seitenansicht), damit das
Seitenverhältnis des Videos berücksichtigt wird.

Winkeldefinitionen (Innenwinkel am mittleren Punkt):
  knee      Hüfte – Knie – Knöchel
  hip       Schulter – Hüfte – Knie
  shoulder  Hüfte – Schulter – Ellenbogen
  elbow     Schulter – Ellenbogen – Handgelenk
  ankle     Knie – Knöchel – Fußspitze
  foot      Ferse → Fußspitze zur Horizontalen (positiv = Spitze nach unten)
  torso     Hüfte → Schulter zur Horizontalen
"""
from __future__ import annotations

import math

import numpy as np
from scipy.signal import find_peaks, savgol_filter

from ..pose.base import KP_INDEX

SIDE_POINTS = ["shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel", "foot_index"]
ANGLE_KEYS = ["knee", "hip", "shoulder", "elbow", "ankle", "foot", "torso"]
# Kennwerte, die summarize() liefert (Reihenfolge/Beschriftung: config/metrics.json)
METRIC_KEYS = ["knee_ext", "knee_flex", "hip_closed", "hip_open", "ankle_bdc", "ankle_range",
               "foot_bdc", "torso", "shoulder", "elbow", "cadence"]


# --------------------------------------------------------------------------- Seite

def detect_side(lm: np.ndarray) -> str:
    """Kameraseitige Körperseite anhand der mittleren Sichtbarkeit bestimmen."""
    def score(side: str) -> float:
        idx = [KP_INDEX[f"{side}_{p}"] for p in SIDE_POINTS]
        return float(np.nanmean(lm[:, idx, 2])) if lm.size else 0.0
    return "left" if score("left") >= score("right") else "right"


# --------------------------------------------------------------------------- Glättung

def smooth_landmarks(lm: np.ndarray, fps: float, min_vis: float) -> np.ndarray:
    """Unsichere Punkte entfernen, kurze Lücken interpolieren, Savitzky-Golay glätten.

    lm: (F, K, 3) normalisierte Koordinaten, NaN = nicht erkannt.
    """
    out = lm.copy()
    frames = out.shape[0]
    if frames == 0:
        return out
    max_gap = max(2, int(round(fps * 0.15)))
    win = max(5, int(round(fps / 12)) | 1)  # ungerade Fensterbreite (~80 ms)
    t = np.arange(frames)
    for k in range(out.shape[1]):
        bad = ~(out[:, k, 2] >= min_vis)
        out[bad, k, :2] = np.nan
        for c in range(2):
            s = out[:, k, c]
            valid = ~np.isnan(s)
            if valid.sum() < 2:
                continue
            filled = np.interp(t, t[valid], s[valid])
            # nur kurze Lücken füllen
            gap_len = _gap_lengths(~valid)
            keep_nan = (~valid) & (gap_len > max_gap)
            if valid.sum() >= win:
                filled = savgol_filter(filled, win, 2, mode="interp")
            filled[keep_nan] = np.nan
            out[:, k, c] = filled
    return out


def _gap_lengths(mask: np.ndarray) -> np.ndarray:
    """Für jedes True-Element die Länge des zusammenhängenden True-Blocks."""
    res = np.zeros(mask.shape[0], dtype=int)
    i = 0
    n = mask.shape[0]
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            res[i:j] = j - i
            i = j
        else:
            i += 1
    return res


# --------------------------------------------------------------------------- Winkel

def _pt(lm_px: np.ndarray, side: str, name: str) -> np.ndarray:
    return lm_px[:, KP_INDEX[f"{side}_{name}"], :2]


def angle3(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Innenwinkel bei b in Grad, vektorisiert über Frames."""
    v1 = a - b
    v2 = c - b
    dot = np.sum(v1 * v2, axis=-1)
    norm = np.linalg.norm(v1, axis=-1) * np.linalg.norm(v2, axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        cos = np.clip(dot / norm, -1.0, 1.0)
    return np.degrees(np.arccos(cos))


def compute_angles(lm: np.ndarray, width: int, height: int, side: str) -> dict[str, np.ndarray]:
    px = lm[..., :2] * np.array([width, height], dtype=np.float64)
    p = {n: _pt(px, side, n) for n in SIDE_POINTS}
    angles = {
        "knee": angle3(p["hip"], p["knee"], p["ankle"]),
        "hip": angle3(p["shoulder"], p["hip"], p["knee"]),
        "shoulder": angle3(p["hip"], p["shoulder"], p["elbow"]),
        "elbow": angle3(p["shoulder"], p["elbow"], p["wrist"]),
        "ankle": angle3(p["knee"], p["ankle"], p["foot_index"]),
    }
    d = p["foot_index"] - p["heel"]
    angles["foot"] = np.degrees(np.arctan2(d[:, 1], np.abs(d[:, 0])))
    d = p["shoulder"] - p["hip"]
    angles["torso"] = np.degrees(np.arctan2(-d[:, 1], np.abs(d[:, 0])))
    return angles


# --------------------------------------------------------------------------- Zyklen

def _fill_nan(x: np.ndarray) -> np.ndarray:
    valid = ~np.isnan(x)
    if valid.sum() < 2:
        return np.zeros_like(x)
    t = np.arange(len(x))
    return np.interp(t, t[valid], x[valid])


def estimate_period(knee: np.ndarray, fps: float) -> float | None:
    """Periodendauer (Frames) per Autokorrelation, Trittfrequenz 35–150 U/min."""
    x = _fill_nan(knee)
    if len(x) < fps:  # weniger als 1 s
        return None
    x = x - x.mean()
    ac = np.correlate(x, x, mode="full")[len(x) - 1:]
    if ac[0] <= 0:
        return None
    ac = ac / ac[0]
    lo = int(fps * 60 / 150)
    hi = min(int(fps * 60 / 35), len(ac) - 1)
    if hi <= lo + 1:
        return None
    lag = lo + int(np.argmax(ac[lo:hi]))
    return float(lag) if ac[lag] > 0.2 else None


def detect_cycles(knee: np.ndarray, fps: float) -> list[dict]:
    """Kurbelumdrehungen von maximaler Kniestreckung zur nächsten.

    Rückgabe: [{"start", "end", "bdc", "tdc"}] – bdc = Frame der max. Streckung
    (≈ unterer Totpunkt), tdc = Frame der max. Beugung (≈ oberer Totpunkt).
    """
    period = estimate_period(knee, fps)
    if not period:
        return []
    x = _fill_nan(knee)
    peaks, _ = find_peaks(x, distance=max(1, int(period * 0.6)), prominence=12)
    cycles = []
    for a, b in zip(peaks[:-1], peaks[1:]):
        if not (0.5 * period <= b - a <= 1.6 * period):
            continue
        seg = knee[a:b + 1]
        if np.isnan(seg).mean() > 0.3:
            continue
        tdc = a + int(np.nanargmin(seg))
        cycles.append({"start": int(a), "end": int(b), "bdc": int(a), "tdc": int(tdc)})
    return cycles


# --------------------------------------------------------------------------- Kennwerte

def _stats(values: list[float]) -> dict | None:
    arr = np.array([v for v in values if v is not None and not math.isnan(v)], dtype=float)
    if arr.size == 0:
        return None
    return {
        "mean": round(float(arr.mean()), 1),
        "std": round(float(arr.std()), 1),
        "min": round(float(arr.min()), 1),
        "max": round(float(arr.max()), 1),
        "n": int(arr.size),
    }


def _nan(fn, arr):
    if arr.size == 0 or np.isnan(arr).all():
        return float("nan")
    return float(fn(arr))


def summarize(angles: dict[str, np.ndarray], cycles: list[dict], fps: float) -> dict:
    per: dict[str, list[float]] = {k: [] for k in METRIC_KEYS}
    if cycles:
        for c in cycles:
            s, e, bdc = c["start"], c["end"], c["bdc"]
            sl = slice(s, e + 1)
            per["knee_ext"].append(_nan(np.nanmax, angles["knee"][sl]))
            per["knee_flex"].append(_nan(np.nanmin, angles["knee"][sl]))
            per["hip_closed"].append(_nan(np.nanmin, angles["hip"][sl]))
            per["hip_open"].append(_nan(np.nanmax, angles["hip"][sl]))
            per["ankle_bdc"].append(float(angles["ankle"][bdc]))
            per["ankle_range"].append(_nan(np.nanmax, angles["ankle"][sl]) - _nan(np.nanmin, angles["ankle"][sl]))
            per["foot_bdc"].append(float(angles["foot"][bdc]))
            for k in ("torso", "shoulder", "elbow"):
                per[k].append(_nan(np.nanmean, angles[k][sl]))
            per["cadence"].append(60.0 * fps / (e - s))
    else:
        # Keine Umdrehungen erkannt (z. B. stehendes Bild): Werte über das ganze Video
        knee = angles["knee"]
        per["knee_ext"].append(_nan(np.nanmax, knee))
        per["knee_flex"].append(_nan(np.nanmin, knee))
        per["hip_closed"].append(_nan(np.nanmin, angles["hip"]))
        per["hip_open"].append(_nan(np.nanmax, angles["hip"]))
        if not np.isnan(knee).all():
            i = int(np.nanargmax(knee))
            per["ankle_bdc"].append(float(angles["ankle"][i]))
            per["foot_bdc"].append(float(angles["foot"][i]))
        for k in ("torso", "shoulder", "elbow"):
            per[k].append(_nan(np.nanmean, angles[k]))
    return {k: _stats(v) for k, v in per.items()}


def cycle_profiles(angles: dict[str, np.ndarray], cycles: list[dict], points: int = 101) -> dict:
    """Mittlerer Winkelverlauf über eine Kurbelumdrehung (0 % = max. Kniestreckung)."""
    out = {}
    if not cycles:
        return out
    grid = np.linspace(0, 1, points)
    for key in ("knee", "hip", "ankle", "foot", "elbow", "shoulder", "torso"):
        rows = []
        for c in cycles:
            seg = angles[key][c["start"]:c["end"] + 1]
            if np.isnan(seg).mean() > 0.3:
                continue
            seg = _fill_nan(seg)
            rows.append(np.interp(grid, np.linspace(0, 1, len(seg)), seg))
        if rows:
            out[key] = [round(float(v), 1) for v in np.mean(rows, axis=0)]
    return out


def representative_frame(angles: dict[str, np.ndarray], cycles: list[dict]) -> int | None:
    """Frame der max. Kniestreckung aus der Umdrehung, die dem Median am nächsten liegt."""
    knee = angles["knee"]
    if cycles:
        vals = [knee[c["bdc"]] for c in cycles]
        med = float(np.nanmedian(vals))
        best = min(cycles, key=lambda c: abs(knee[c["bdc"]] - med) if not math.isnan(knee[c["bdc"]]) else 1e9)
        return best["bdc"]
    if np.isnan(knee).all():
        return None
    return int(np.nanargmax(knee))


def to_json_series(x: np.ndarray) -> list[float | None]:
    return [None if math.isnan(v) else round(float(v), 1) for v in x]
