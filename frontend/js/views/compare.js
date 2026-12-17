// Mehrere Videos nebeneinander vergleichen.
import { api } from "../api.js";
import { lineChart } from "../chart.js";
import { themeColors } from "../overlay.js";
import { AnalysisPlayer, loadVideoData } from "../player.js";
import { clear, fmt, h } from "../ui.js";
import { controlBar, metricsTable } from "./shared.js";

const PROFILE_KEYS = [
  ["knee", "Knie"], ["hip", "Hüfte"], ["ankle", "Fuß (Sprunggelenk)"],
  ["elbow", "Ellenbogen"], ["shoulder", "Schulter"], ["torso", "Rücken"],
];

export async function compareView(app, idList) {
  const ids = idList.split(",").map(Number).slice(0, 4);
  const [cfg, ...datas] = await Promise.all([api.config(), ...ids.map(loadVideoData)]);
  const fitting = await api.get(`/api/fittings/${datas[0].video.fitting_id}`);
  const css = getComputedStyle(document.documentElement);
  const vColors = [1, 2, 3, 4].map((i) => css.getPropertyValue(`--v${i}`).trim());
  const colors = themeColors();
  const players = datas.map((d) => new AnalysisPlayer(d));

  // ------------------------------------------------------------ Kacheln
  const tiles = players.map((p, i) => {
    const live = h("div.mini-angles");
    const upd = (f) => {
      const a = p.anglesAt(f);
      clear(live, cfg.metrics.live_angles.map((m) =>
        h("span", { style: { "--c": colors[m.key] } }, `${m.label} `, h("b", a[m.key] == null ? "–" : `${Math.round(a[m.key])}°`))));
    };
    p.onFrame(upd);
    return h("div.compare-tile", { style: { "--vc": vColors[i] } },
      h("div.tile-head", h("i.dot"), h("strong", p.meta.label), p.meta.notes ? h("small", p.meta.notes) : null),
      h("div.player-frame", p.el),
      h("div.tile-controls",
        h("button.btn.icon.small", { onclick: () => p.step(-1) }, "◂"),
        h("button.btn.icon.small", { onclick: () => p.toggle() }, "▶"),
        h("button.btn.icon.small", { onclick: () => p.step(1) }, "▸"),
        h("button.btn.small", { onclick: () => p.jumpBDC(1) }, "Unten ▸"),
        live));
  });

  const syncAll = () => players.forEach((p) => {
    const f = p.meta.report_frame ?? p.analysis.report_frame ?? p.analysis.cycles[0]?.bdc ?? 0;
    p.seekFrame(f);
  });

  // ------------------------------------------------------------ Profil-Diagramm
  const chartBox = h("div");
  let profileKey = "knee";
  const metricByAngle = { knee: "knee_ext", hip: "hip_closed", ankle: "ankle_bdc", elbow: "elbow", shoulder: "shoulder", torso: "torso" };
  function drawProfile() {
    const series = datas.map((d, i) => ({
      label: d.video.label, color: vColors[i], values: d.analysis.profiles?.[profileKey] || [],
    })).filter((s) => s.values.length);
    if (!series.length) return clear(chartBox, h("p.muted", "Keine Kurbelumdrehungen erkannt."));
    const target = cfg.metrics.metrics.find((m) => m.key === metricByAngle[profileKey])?.target;
    clear(chartBox, lineChart(series, {
      height: 240, xMax: 100, xLabel: (i) => `${Math.round(i)} %`,
      band: profileKey === "knee" ? null : target || null,
    }).el);
  }
  const profileSel = h("div.segmented", PROFILE_KEYS.map(([k, l]) =>
    h("button", { class: k === profileKey ? "active" : "", onclick: (e) => {
      profileKey = k;
      profileSel.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === e.target));
      drawProfile();
    } }, l)));

  clear(app,
    h("nav.crumbs",
      h("a", { href: "#/" }, "Kunden"),
      h("a", { href: `#/customers/${fitting.customer.id}` }, fmt.name(fitting.customer)),
      h("a", { href: `#/fittings/${fitting.id}` }, `Fitting ${fmt.date(fitting.date)}`),
      h("span", "Vergleich")),
    h("div.page-head",
      h("h1", "Vergleich"),
      h("a.btn", { href: `#/fittings/${fitting.id}` }, "Zurück zum Fitting")),
    h(`div.compare-grid.n${players.length}`, tiles),
    controlBar(players, { onSync: syncAll }),
    h("section.card",
      h("h2", "Kennwerte im Vergleich"),
      h("p.muted", "Mittelwerte über alle erkannten Kurbelumdrehungen. Grün = im Zielbereich, Orange = darunter, Rot = darüber. Δ = letzte Spalte minus erste."),
      metricsTable(cfg.metrics.metrics, datas.map((d) => ({ label: d.video.label, summary: d.video.summary })),
        { delta: true, colors: vColors })),
    h("section.card",
      h("div.card-head", h("h2", "Winkelverlauf über eine Kurbelumdrehung"), profileSel),
      h("p.muted", "0 % = maximale Kniestreckung (unten). Mittelwert aller Umdrehungen."),
      chartBox),
  );
  drawProfile();
  syncAll();
  return () => players.forEach((p) => p.destroy());
}
