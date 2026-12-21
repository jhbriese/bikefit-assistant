// Simple SVG line chart (no external libraries).
import { fmt } from "./ui.js";

const NS = "http://www.w3.org/2000/svg";
const s = (tag, attrs = {}, ...kids) => {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  el.append(...kids);
  return el;
};

/**
 * @param series [{label, color, values:[number|null], dash?}]
 * @param opts   {height, xMax, xLabel(i)->string, unit, fine: small values, onClick(x), band:[min,max]}
 * @returns {el, setCursor(x)}
 */
export function lineChart(series, opts = {}) {
  const W = opts.width || 800, H = opts.height || 220;
  const pad = { l: 44, r: 12, t: 12, b: 26 };
  const all = series.flatMap((se) => se.values.filter((v) => v != null));
  if (opts.band) all.push(...opts.band);
  let yMin = Math.min(...all), yMax = Math.max(...all);
  if (!all.length) { yMin = 0; yMax = 1; }
  const span = Math.max(opts.fine ? 2 : 10, yMax - yMin);
  const step = opts.fine ? [0.5, 1, 2, 5, 10, 20].find((x) => span / x <= 6) ?? 50 : null;
  const round = step ?? 10;
  yMin = Math.floor((yMin - span * 0.08) / round) * round;
  yMax = Math.ceil((yMax + span * 0.08) / round) * round;
  const n = Math.max(...series.map((se) => se.values.length), 2);
  const xMax = opts.xMax ?? n - 1;
  const X = (i) => pad.l + (i / xMax) * (W - pad.l - pad.r);
  const Y = (v) => pad.t + (1 - (v - yMin) / (yMax - yMin)) * (H - pad.t - pad.b);

  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", preserveAspectRatio: "none" });
  if (opts.band) {
    svg.append(s("rect", { x: pad.l, width: W - pad.l - pad.r, y: Y(opts.band[1]),
      height: Y(opts.band[0]) - Y(opts.band[1]), class: "chart-band" }));
  }
  const grid = step ?? ((yMax - yMin) / 10 > 10 ? 20 : 10);
  for (let v = yMin; v <= yMax; v += grid) {
    svg.append(s("line", { x1: pad.l, x2: W - pad.r, y1: Y(v), y2: Y(v), class: "chart-grid" }));
    svg.append(s("text", { x: pad.l - 6, y: Y(v) + 4, class: "chart-label", "text-anchor": "end" }, `${fmt.num(v, grid % 1 ? 1 : 0)}${opts.unit ?? "°"}`));
  }
  if (opts.xLabel) {
    for (let k = 0; k <= 4; k++) {
      const i = (xMax * k) / 4;
      svg.append(s("text", { x: X(i), y: H - 6, class: "chart-label", "text-anchor": k === 0 ? "start" : k === 4 ? "end" : "middle" }, opts.xLabel(i)));
    }
  }
  for (const se of series) {
    let d = "", pen = false;
    se.values.forEach((v, i) => {
      if (v == null) { pen = false; return; }
      d += `${pen ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`;
      pen = true;
    });
    svg.append(s("path", { d, class: "chart-line", stroke: se.color, "stroke-dasharray": se.dash || null }));
  }
  const cursor = s("line", { y1: pad.t, y2: H - pad.b, class: "chart-cursor", visibility: "hidden" });
  svg.append(cursor);

  if (opts.onClick) {
    svg.style.cursor = "pointer";
    const handler = (e) => {
      const r = svg.getBoundingClientRect();
      const px = ((e.clientX - r.left) / r.width) * W;
      const i = ((px - pad.l) / (W - pad.l - pad.r)) * xMax;
      opts.onClick(Math.max(0, Math.min(xMax, i)));
    };
    svg.addEventListener("pointerdown", (e) => {
      handler(e);
      const move = (ev) => handler(ev);
      svg.addEventListener("pointermove", move);
      svg.addEventListener("pointerup", () => svg.removeEventListener("pointermove", move), { once: true });
    });
  }

  const legend = document.createElement("div");
  legend.className = "chart-legend";
  for (const se of series) {
    const item = document.createElement("span");
    item.innerHTML = `<i style="background:${se.color}"></i>`;
    item.append(se.label);
    legend.append(item);
  }
  const el = document.createElement("div");
  el.className = "chart-wrap";
  el.append(svg, legend);
  return {
    el,
    setCursor(i) {
      cursor.setAttribute("visibility", "visible");
      cursor.setAttribute("x1", X(i));
      cursor.setAttribute("x2", X(i));
    },
  };
}
