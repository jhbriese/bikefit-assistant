// Gemeinsame Bausteine für Einzel- und Vergleichsansicht.
import { fmt, h, rate } from "../ui.js";

/** Steuerleiste für einen oder mehrere Player (synchron). */
export function controlBar(players, { extra = [], onSync } = {}) {
  const all = (fn) => players.forEach(fn);
  const playBtn = h("button.btn.icon.primary", { title: "Abspielen / Pause", onclick: () => {
    const anyPlaying = players.some((p) => p.playing);
    all((p) => (anyPlaying ? p.pause() : p.play()));
  } }, "▶");
  const sync = () => { playBtn.textContent = players.some((p) => p.playing) ? "❚❚" : "▶"; };
  for (const p of players) {
    p.videoEl.addEventListener("play", sync);
    p.videoEl.addEventListener("pause", sync);
  }
  const speed = h("select", { title: "Geschwindigkeit", onchange: (e) => all((p) => p.setRate(Number(e.target.value))) },
    [0.1, 0.25, 0.5, 1].map((r) => h("option", { value: r, selected: r === 0.5 }, `${String(r).replace(".", ",")}×`)));
  all((p) => p.setRate(0.5));
  const overlay = h("label.toggle",
    h("input", { type: "checkbox", checked: true, onchange: (e) => all((p) => p.setOverlay(e.target.checked)) }),
    h("span", "Overlay"));

  return h("div.controls",
    h("button.btn.icon", { title: "Vorheriger unterer Totpunkt", onclick: () => all((p) => p.jumpBDC(-1)) }, "◂ Unten"),
    h("button.btn.icon", { title: "1 Bild zurück", onclick: () => all((p) => p.step(-1)) }, "◂ 1"),
    playBtn,
    h("button.btn.icon", { title: "1 Bild vor", onclick: () => all((p) => p.step(1)) }, "1 ▸"),
    h("button.btn.icon", { title: "Nächster unterer Totpunkt", onclick: () => all((p) => p.jumpBDC(1)) }, "Unten ▸"),
    speed,
    overlay,
    onSync && h("button.btn", { onclick: onSync, title: "Alle Videos auf max. Kniestreckung ausrichten" }, "Synchronisieren"),
    ...extra);
}

const fmtVal = (m, s) => (s ? `${fmt.num(s.mean, m.key === "cadence" ? 0 : 1)}` : "–");

/**
 * Tabelle der Kennwerte.
 * columns: [{label, summary}] – erste Spalte ist die Referenz für Δ.
 */
export function metricsTable(metrics, columns, { showStd = false, delta = false, colors } = {}) {
  const head = h("tr",
    h("th", "Kennwert"),
    h("th.target", "Ziel"),
    columns.map((c, i) => h("th", colors ? { style: { "--c": colors[i] }, class: "colored" } : {}, c.label)),
    delta && columns.length > 1 ? h("th", "Δ") : null);

  const rows = metrics.map((m) => {
    const vals = columns.map((c) => c.summary?.[m.key]);
    if (vals.every((v) => !v)) return null;
    const first = vals[0]?.mean, last = vals.at(-1)?.mean;
    const d = first != null && last != null ? last - first : null;
    return h("tr",
      h("td", { title: m.help || "" }, m.label),
      h("td.target", m.target ? `${m.target[0]}–${m.target[1]}${m.unit}` : ""),
      vals.map((s) => h(`td.val.${rate(s?.mean, m.target)}`,
        fmtVal(m, s), s && m.unit !== "U/min" ? "°" : s ? " U/min" : "",
        showStd && s && s.n > 1 ? h("small", ` ±${fmt.num(s.std, 1)}`) : null)),
      delta && columns.length > 1
        ? h("td.delta", d == null ? "" : `${d > 0 ? "+" : ""}${fmt.num(d, 1)}`) : null);
  });
  return h("div.table-scroll", h("table.metrics", h("thead", head), h("tbody", rows)));
}
