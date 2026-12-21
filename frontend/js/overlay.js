// Draw the stick figure overlay on a canvas.
// Colours come from CSS variables (css/theme.css: --c-knee, --c-hip, ...).

import { fmt } from "./ui.js";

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

/** Points of one side of the body that can be drawn (and moved). */
export const SIDE_JOINTS = ["ear", "shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel", "foot_index"];

/** Points shown in the view from behind (both sides of the body). */
export const REAR_JOINTS = ["left", "right"].flatMap((s) =>
  ["ear", "shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel"].map((n) => `${s}_${n}`));
const REAR_SEGMENTS = [["left_shoulder", "right_shoulder"], ["left_hip", "right_hip"],
  ...["left", "right"].flatMap((s) => [["shoulder", "elbow"], ["elbow", "wrist"], ["shoulder", "hip"],
    ["hip", "knee"], ["knee", "ankle"], ["ankle", "heel"]].map((seg) => seg.map((n) => `${s}_${n}`)))];
const REAR_TILTS = { pelvis: ["left_hip", "right_hip"], shoulders: ["left_shoulder", "right_shoulder"] };

/** Key point of the pose model for a joint; without a side (view from behind) names are complete already. */
export const keypointName = (side, name) => (side ? `${side}_${name}` : name);

const kpIndexOf = (pose) => (pose._kpIndex ??= Object.fromEntries(pose.keypoints.map((k, i) => [k, i])));

/** Screen positions of the joints {name: [x, y] | null} for one frame (flat array as in pose.json).
 *  side = null: view from behind */
export function jointPositions(pose, fr, side, rect) {
  const kpIndex = kpIndexOf(pose);
  const P = {};
  for (const n of side ? SIDE_JOINTS : REAR_JOINTS) {
    const i = kpIndex[keypointName(side, n)] * 3;
    const x = fr?.[i], y = fr?.[i + 1];
    P[n] = x == null ? null : [rect.x + x * rect.w, rect.y + y * rect.h];
  }
  return P;
}

/** View from behind, as on the server (analysis/rear.py). reference: {x, width} from analysis.json */
function computeRear(P, reference) {
  const tilt = ([l, r]) => (P[l] && P[r]
    ? (Math.atan2(P[r][1] - P[l][1], Math.abs(P[r][0] - P[l][0])) * 180) / Math.PI : null);
  return {
    pelvis: tilt(REAR_TILTS.pelvis),
    shoulders: tilt(REAR_TILTS.shoulders),
    sway: P.left_hip && P.right_hip && reference?.width
      ? (((P.left_hip[0] + P.right_hip[0]) / 2 - reference.x) / reference.width) * 100 : null,
  };
}

/** Calculate angles of a frame as on the server (analysis/angles.py) – for the preview while dragging. */
export function computeAngles(pose, fr, side, reference) {
  const P = jointPositions(pose, fr, side, { x: 0, y: 0, w: pose.width, h: pose.height });
  if (!side) return computeRear(P, reference);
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

const REAR_KEYS = new Set(["pelvis", "shoulders", "sway"]);
/** Live value for display: whole degrees from the side; small movements from behind with sign and decimal. */
export function formatAngle(key, val) {
  if (val == null) return "–";
  if (!REAR_KEYS.has(key)) return `${Math.round(val)}°`;
  const n = Math.round(val * 10) / 10 || 0;
  return `${n > 0 ? "+" : ""}${fmt.num(n, 1)}${key === "sway" ? " %" : "°"}`;
}

let colors;
/** Read the theme colours again after they were changed. */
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
    pelvis: v("--c-hip", "#ff783c"),
    shoulders: v("--c-shoulder", "#a078ff"),
    sway: v("--c-torso", "#ffd166"),
  };
  return colors;
}

/**
 * @param ctx      CanvasRenderingContext2D
 * @param pose     {keypoints:[...], frames:[[x,y,v,...]|null]}
 * @param index    frame index
 * @param side     "left" | "right" | null (view from behind)
 * @param angles   {knee: number|null, ...} for this frame
 * @param rect     {x, y, w, h} area of the video picture on the canvas
 * @param opts     {scale, labels: true, frame: frame data instead of pose.frames[index], active: point name, edited: Set}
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

  // Lines with a dark outline
  for (const [stroke, width] of [["rgba(0,0,0,.6)", lw + 3], [c.line, lw]]) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = width;
    ctx.beginPath();
    for (const [a, b] of side ? SEGMENTS : REAR_SEGMENTS) {
      if (!P[a] || !P[b]) continue;
      ctx.moveTo(...P[a]);
      ctx.lineTo(...P[b]);
    }
    ctx.stroke();
  }

  if (!side) {
    // pelvis and shoulder line with a horizontal reference
    for (const [key, [a, b]] of Object.entries(REAR_TILTS)) {
      if (!P[a] || !P[b]) continue;
      const my = (P[a][1] + P[b][1]) / 2, ext = Math.abs(P[b][0] - P[a][0]) * 0.35;
      ctx.strokeStyle = hexA(c[key], 0.6);
      ctx.lineWidth = Math.max(1, lw / 2);
      ctx.setLineDash([6 * s, 5 * s]);
      ctx.beginPath();
      ctx.moveTo(Math.min(P[a][0], P[b][0]) - ext, my);
      ctx.lineTo(Math.max(P[a][0], P[b][0]) + ext, my);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.strokeStyle = c[key];
      ctx.lineWidth = lw * 1.4;
      ctx.beginPath();
      ctx.moveTo(...P[a]);
      ctx.lineTo(...P[b]);
      ctx.stroke();
    }
  }

  // Angle arcs
  const r = 30 * s;
  const arcs = side ? Object.entries(ANGLE_JOINTS) : [];
  for (const [key, [a, v, b]] of arcs) {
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

  // Joint points (larger in edit mode, moved points highlighted)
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

  // Labels
  if (opts.labels !== false && angles) {
    ctx.font = `600 ${Math.round(Math.max(12, 17 * s))}px system-ui, -apple-system, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const label = (text, tx, ty, color) => {
      const tw = ctx.measureText(text).width + 12 * s + 6;
      const th = 22 * s + 4;
      ctx.fillStyle = "rgba(15,15,20,.85)";
      roundRect(ctx, tx - tw / 2, ty - th / 2, tw, th, th / 2);
      ctx.fill();
      ctx.strokeStyle = color;
      ctx.lineWidth = Math.max(1, lw / 2);
      ctx.stroke();
      ctx.fillStyle = "#fff";
      ctx.fillText(text, tx, ty + 1);
    };
    for (const [key, [a, b]] of side ? [] : Object.entries(REAR_TILTS)) {
      if (angles[key] == null || !P[a] || !P[b]) continue;
      label(formatAngle(key, angles[key]), (P[a][0] + P[b][0]) / 2, (P[a][1] + P[b][1]) / 2 - 30 * s, c[key]);
    }
    for (const [key, [a, v, b]] of arcs) {
      const val = angles[key];
      if (val == null || !P[a] || !P[v] || !P[b]) continue;
      const u1 = norm([P[a][0] - P[v][0], P[a][1] - P[v][1]]);
      const u2 = norm([P[b][0] - P[v][0], P[b][1] - P[v][1]]);
      const bis = norm([u1[0] + u2[0], u1[1] + u2[1]]);
      const off = r * 1.9;
      label(formatAngle(key, val), P[v][0] - bis[0] * off, P[v][1] - bis[1] * off, c[key]);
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
