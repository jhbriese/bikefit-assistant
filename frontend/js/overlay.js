// Strichmännchen-Overlay auf einem Canvas zeichnen.
// Farben kommen aus CSS-Variablen (css/theme.css: --c-knee, --c-hip, ...).

const SEGMENTS = [
  ["ear", "shoulder"],
  ["shoulder", "elbow"], ["elbow", "wrist"],
  ["shoulder", "hip"], ["hip", "knee"], ["knee", "ankle"],
  ["ankle", "heel"], ["heel", "foot_index"], ["ankle", "foot_index"],
];

export const ANGLE_JOINTS = {
  hip: ["shoulder", "hip", "knee"],
  knee: ["hip", "knee", "ankle"],
  ankle: ["knee", "ankle", "foot_index"],
  shoulder: ["hip", "shoulder", "elbow"],
  elbow: ["shoulder", "elbow", "wrist"],
};

/** Punkte einer Körperseite, die gezeichnet (und verschoben) werden können. */
export const SIDE_JOINTS = ["ear", "shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel", "foot_index"];

const kpIndexOf = (pose) => (pose._kpIndex ??= Object.fromEntries(pose.keypoints.map((k, i) => [k, i])));

/** Bildschirmpositionen der Gelenke {name: [x, y] | null} für ein Bild (flaches Array wie in pose.json). */
export function jointPositions(pose, fr, side, rect) {
  const kpIndex = kpIndexOf(pose);
  const P = {};
  for (const n of SIDE_JOINTS) {
    const i = kpIndex[`${side}_${n}`] * 3;
    const x = fr?.[i], y = fr?.[i + 1];
    P[n] = x == null ? null : [rect.x + x * rect.w, rect.y + y * rect.h];
  }
  return P;
}

/** Winkel wie im Server (analysis/angles.py) aus einem Bild berechnen – für die Vorschau beim Verschieben. */
export function computeAngles(pose, fr, side) {
  const P = jointPositions(pose, fr, side, { x: 0, y: 0, w: pose.width, h: pose.height });
  const ang3 = (a, b, c) => {
    if (!P[a] || !P[b] || !P[c]) return null;
    const v1 = [P[a][0] - P[b][0], P[a][1] - P[b][1]], v2 = [P[c][0] - P[b][0], P[c][1] - P[b][1]];
    const n = Math.hypot(...v1) * Math.hypot(...v2);
    if (!n) return null;
    return (Math.acos(Math.max(-1, Math.min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / n))) * 180) / Math.PI;
  };
  const out = Object.fromEntries(Object.entries(ANGLE_JOINTS).map(([k, [a, b, c]]) => [k, ang3(a, b, c)]));
  const dir = (a, b, sign) => {
    if (!P[a] || !P[b]) return null;
    const dx = P[b][0] - P[a][0], dy = P[b][1] - P[a][1];
    return (Math.atan2(sign * dy, Math.abs(dx)) * 180) / Math.PI;
  };
  out.foot = dir("heel", "foot_index", 1);
  out.torso = dir("hip", "shoulder", -1);
  return out;
}

let colors;
/** Nach Änderung der Theme-Farben neu einlesen. */
export function resetThemeColors() { colors = null; }

export function themeColors() {
  if (colors) return colors;
  const cs = getComputedStyle(document.documentElement);
  const v = (n, d) => cs.getPropertyValue(n).trim() || d;
  colors = {
    line: v("--overlay-line", "#fff"),
    joint: v("--overlay-joint", "#ffc400"),
    knee: v("--c-knee", "#00c8ff"),
    hip: v("--c-hip", "#ff783c"),
    shoulder: v("--c-shoulder", "#a078ff"),
    elbow: v("--c-elbow", "#50dc78"),
    ankle: v("--c-ankle", "#ff50a0"),
    torso: v("--c-torso", "#ffd166"),
    foot: v("--c-foot", "#ff50a0"),
  };
  return colors;
}

/**
 * @param ctx      CanvasRenderingContext2D
 * @param pose     {keypoints:[...], frames:[[x,y,v,...]|null]}
 * @param index    Frame-Index
 * @param side     "left" | "right"
 * @param angles   {knee: Zahl|null, ...} für diesen Frame
 * @param rect     {x, y, w, h} Bildbereich des Videos auf dem Canvas
 * @param opts     {scale, labels: true, frame: Bilddaten statt pose.frames[index], active: Punktname, edited: Set}
 */
export function drawPose(ctx, pose, index, side, angles, rect, opts = {}) {
  const fr = opts.frame ?? pose.frames[index];
  if (!fr) return;
  const c = themeColors();
  const s = opts.scale ?? Math.max(rect.w, rect.h) / 900;
  const P = jointPositions(pose, fr, side, rect);
  const lw = Math.max(2, 3.5 * s);

  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  // Linien mit dunkler Kontur
  for (const [stroke, width] of [["rgba(0,0,0,.6)", lw + 3], [c.line, lw]]) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = width;
    ctx.beginPath();
    for (const [a, b] of SEGMENTS) {
      if (!P[a] || !P[b]) continue;
      ctx.moveTo(...P[a]);
      ctx.lineTo(...P[b]);
    }
    ctx.stroke();
  }

  // Winkelbögen
  const r = 30 * s;
  for (const [key, [a, v, b]] of Object.entries(ANGLE_JOINTS)) {
    if (!P[a] || !P[v] || !P[b]) continue;
    let a1 = Math.atan2(P[a][1] - P[v][1], P[a][0] - P[v][0]);
    let a2 = Math.atan2(P[b][1] - P[v][1], P[b][0] - P[v][0]);
    let d = (a2 - a1 + 4 * Math.PI) % (2 * Math.PI);
    if (d > Math.PI) { [a1, a2] = [a2, a1]; d = 2 * Math.PI - d; }
    ctx.fillStyle = hexA(c[key], 0.25);
    ctx.strokeStyle = c[key];
    ctx.lineWidth = lw;
    ctx.beginPath();
    ctx.moveTo(...P[v]);
    ctx.arc(P[v][0], P[v][1], r, a1, a1 + d);
    ctx.closePath();
    ctx.fill();
    ctx.beginPath();
    ctx.arc(P[v][0], P[v][1], r, a1, a1 + d);
    ctx.stroke();
  }

  // Gelenkpunkte (im Bearbeiten-Modus größer, verschobene Punkte markiert)
  const big = opts.editing ? 2.2 : 1;
  for (const [name, p] of Object.entries(P)) {
    if (!p) continue;
    const r0 = (lw + 2.5) * big;
    ctx.fillStyle = "rgba(0,0,0,.7)";
    ctx.beginPath(); ctx.arc(p[0], p[1], r0, 0, 7); ctx.fill();
    ctx.fillStyle = opts.edited?.has(name) ? "#fff" : c.joint;
    ctx.beginPath(); ctx.arc(p[0], p[1], (lw + 0.8) * big, 0, 7); ctx.fill();
    if (name === opts.active) {
      ctx.strokeStyle = c.joint;
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(p[0], p[1], r0 + 6, 0, 7); ctx.stroke();
    }
  }

  // Beschriftungen
  if (opts.labels !== false && angles) {
    ctx.font = `600 ${Math.round(Math.max(12, 17 * s))}px system-ui, -apple-system, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const [key, [a, v, b]] of Object.entries(ANGLE_JOINTS)) {
      const val = angles[key];
      if (val == null || !P[a] || !P[v] || !P[b]) continue;
      const u1 = norm([P[a][0] - P[v][0], P[a][1] - P[v][1]]);
      const u2 = norm([P[b][0] - P[v][0], P[b][1] - P[v][1]]);
      const bis = norm([u1[0] + u2[0], u1[1] + u2[1]]);
      const off = r * 1.9;
      const tx = P[v][0] - bis[0] * off, ty = P[v][1] - bis[1] * off;
      const text = `${Math.round(val)}°`;
      const tw = ctx.measureText(text).width + 12 * s + 6;
      const th = 22 * s + 4;
      ctx.fillStyle = "rgba(15,15,20,.85)";
      roundRect(ctx, tx - tw / 2, ty - th / 2, tw, th, th / 2);
      ctx.fill();
      ctx.strokeStyle = c[key];
      ctx.lineWidth = Math.max(1, lw / 2);
      ctx.stroke();
      ctx.fillStyle = "#fff";
      ctx.fillText(text, tx, ty + 1);
    }
  }
  ctx.restore();
}

function norm([x, y]) {
  const l = Math.hypot(x, y) || 1;
  return [x / l, y / l];
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function hexA(color, a) {
  const m = /^#([0-9a-f]{6})$/i.exec(color);
  if (!m) return color;
  const n = parseInt(m[1], 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
}
