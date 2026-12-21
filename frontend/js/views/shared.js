// Building blocks shared by the single, comparison and report views.
import { t } from "../i18n.js";
import { profileFor } from "../bike.js";
import { formatAngle } from "../overlay.js";
import { clear, fmt, h, rate } from "../ui.js";

/** Angles shown live during playback, depending on the camera view. */
export const liveAngles = (analysis) => (analysis.view === "rear"
  ? ["pelvis", "shoulders", "sway"] : ["knee", "hip", "shoulder", "elbow", "ankle", "torso"]);

/** Compact list of the live angles of a player. */
export function miniAngles(player, colors) {
  const el = h("div.mini-angles");
  player.onFrame((f) => {
    const a = player.anglesAt(f);
    clear(el, liveAngles(player.analysis).map((k) => h("span", { style: { "--c": colors[k] }, title: angleHint(k) },
      `${t(`angle.${k}`)} `, h("b", formatAngle(k, a[k])))));
  });
  return el;
}

/** Explanation of an angle (tooltip) */
export const angleHint = (key) => (key === "sway" ? t("unit.hipWidth") : null);

/** Curves of the rear view are small, "sway" is a percentage. */
export const chartOptions = (key) => ({ fine: ["pelvis", "shoulders", "sway"].includes(key), unit: key === "sway" ? " %" : "°" });

/** Visible metrics with the target ranges of a fitting's bike type (profile). */
export function visibleMetrics(cfg, bikeType) {
  const targets = profileFor(cfg, bikeType)?.targets || {};
  return cfg.metrics.metrics.filter((m) => !m.hidden).map((m) => ({ ...m, target: targets[m.key] || null }));
}

/** Note stating which target ranges apply (bike type). */
export function profileNote(cfg, bikeType) {
  const p = profileFor(cfg, bikeType);
  return p ? h("p.muted.small.profile-note", t("metrics.profile", { name: p.label })) : null;
}

export const metricUnit = (m) => (m.key === "cadence" ? ` ${t("unit.rpm")}` : m.key === "pelvis_sway" ? " %" : "°");

/** Control bar for one or more players (in sync). */
export function controlBar(players, { extra = [], onSync } = {}) {
  const all = (fn) => players.forEach(fn);
  const playBtn = h("button.btn.icon.primary", { title: t("player.playPause"), onclick: () => {
    const anyPlaying = players.some((p) => p.playing);
    all((p) => (anyPlaying ? p.pause() : p.play()));
  } }, "▶");
  const sync = () => { playBtn.textContent = players.some((p) => p.playing) ? "❚❚" : "▶"; };
  for (const p of players) {
    p.videoEl.addEventListener("play", sync);
    p.videoEl.addEventListener("pause", sync);
  }
  const speed = h("select", { title: t("player.speed"), onchange: (e) => all((p) => p.setRate(Number(e.target.value))) },
    [0.1, 0.25, 0.5, 1].map((r) => h("option", { value: r, selected: r === 0.5 }, `${fmt.input(r)}×`)));
  all((p) => p.setRate(0.5));
  const overlay = h("label.toggle",
    h("input", { type: "checkbox", checked: true, onchange: (e) => all((p) => p.setOverlay(e.target.checked)) }),
    h("span", t("player.overlay")));

  return h("div.controls",
    h("button.btn.icon", { title: t("player.prevBdc"), onclick: () => all((p) => p.jumpBDC(-1)) }, `◂ ${t("player.bottom")}`),
    h("button.btn.icon", { title: t("player.frameBack"), onclick: () => all((p) => p.step(-1)) }, "◂ 1"),
    playBtn,
    h("button.btn.icon", { title: t("player.frameFwd"), onclick: () => all((p) => p.step(1)) }, "1 ▸"),
    h("button.btn.icon", { title: t("player.nextBdc"), onclick: () => all((p) => p.jumpBDC(1)) }, `${t("player.bottom")} ▸`),
    speed,
    overlay,
    onSync && h("button.btn", { onclick: onSync, title: t("player.syncHint") }, t("player.sync")),
    ...extra);
}

const fmtVal = (m, s) => (s ? `${fmt.num(s.mean, m.key === "cadence" ? 0 : 1)}` : "–");

/**
 * Table of metrics.
 * columns: [{label, summary}] – the first column is the reference for Δ.
 */
export function metricsTable(metrics, columns, { showStd = false, delta = false, colors } = {}) {
  const head = h("tr",
    h("th", t("metrics.metric")),
    h("th.target", t("metrics.target")),
    columns.map((c, i) => h("th", colors ? { style: { "--c": colors[i] }, class: "colored" } : {}, c.label)),
    delta && columns.length > 1 ? h("th", "Δ") : null);

  const rows = metrics.map((m) => {
    const vals = columns.map((c) => c.summary?.[m.key]);
    if (vals.every((v) => !v)) return null;
    const first = vals[0]?.mean, last = vals.at(-1)?.mean;
    const d = first != null && last != null ? last - first : null;
    return h("tr",
      h("td", { title: m.help }, m.label),
      h("td.target", m.target ? `${m.target[0]}–${m.target[1]}${metricUnit(m)}` : ""),
      vals.map((s) => h(`td.val.${rate(s?.mean, m.target)}`,
        fmtVal(m, s), s ? metricUnit(m) : "",
        showStd && s && s.n > 1 ? h("small", ` ±${fmt.num(s.std, 1)}`) : null)),
      delta && columns.length > 1
        ? h("td.delta", d == null ? "" : `${d > 0 ? "+" : ""}${fmt.num(d, 1)}`) : null);
  });
  return h("div.table-scroll", h("table.metrics", h("thead", head), h("tbody", rows)));
}
