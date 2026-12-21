// Compare several videos side by side.
import { api } from "../api.js";
import { castControl } from "../cast.js";
import { lineChart } from "../chart.js";
import { t } from "../i18n.js";
import { themeColors } from "../overlay.js";
import { AnalysisPlayer, loadVideoData } from "../player.js";
import { clear, fmt, h } from "../ui.js";
import { chartOptions, controlBar, metricsTable, miniAngles, profileNote, visibleMetrics } from "./shared.js";

const PROFILE_KEYS = {
  side: ["knee", "hip", "ankle", "elbow", "shoulder", "torso"],
  rear: ["pelvis", "shoulders", "sway"],
};
const METRIC_BY_ANGLE = { knee: "knee_ext", hip: "hip_closed", ankle: "ankle_bdc", elbow: "elbow", shoulder: "shoulder", torso: "torso" };

export async function compareView(app, idList) {
  const ids = idList.split(",").map(Number).slice(0, 4);
  const [cfg, ...datas] = await Promise.all([api.config(), ...ids.map((vid) => loadVideoData(vid))]);
  const view = datas[0].video.view;
  const rear = view === "rear";
  if (datas.some((d) => d.video.view !== view)) throw new Error(t("videos.sameView"));
  const fitting = await api.get(`/api/fittings/${datas[0].video.fitting_id}`);
  const css = getComputedStyle(document.documentElement);
  const vColors = [1, 2, 3, 4].map((i) => css.getPropertyValue(`--v${i}`).trim());
  const colors = themeColors();
  const players = datas.map((d) => new AnalysisPlayer(d));

  // ------------------------------------------------------------ tiles
  const tiles = players.map((p, i) => {
    const live = miniAngles(p, colors);
    return h("div.compare-tile", { style: { "--vc": vColors[i] } },
      h("div.tile-head", h("i.dot"), h("strong", p.meta.label), p.meta.notes ? h("small", p.meta.notes) : null),
      h("div.player-frame", p.el),
      h("div.tile-controls",
        h("button.btn.icon.small", { title: t("player.frameBack"), onclick: () => p.step(-1) }, "◂"),
        h("button.btn.icon.small", { title: t("player.playPause"), onclick: () => p.toggle() }, "▶"),
        h("button.btn.icon.small", { title: t("player.frameFwd"), onclick: () => p.step(1) }, "▸"),
        h("button.btn.small", { onclick: () => p.jumpBDC(1) }, `${t("player.bottom")} ▸`),
        live));
  });

  const syncAll = () => players.forEach((p) => {
    p.seekFrame(p.meta.report_frame ?? p.analysis.report_frame ?? p.analysis.cycles[0]?.bdc ?? 0);
  });

  // ------------------------------------------------------------ profile chart
  const chartBox = h("div");
  let profileKey = PROFILE_KEYS[view][0];
  function drawProfile() {
    const series = datas.map((d, i) => ({
      label: d.video.label, color: vColors[i], values: d.analysis.profiles?.[profileKey] || [],
    })).filter((s) => s.values.length);
    if (!series.length) return clear(chartBox, h("p.muted", t("compare.noCycles")));
    const target = visibleMetrics(cfg, fitting.bike_type).find((m) => m.key === METRIC_BY_ANGLE[profileKey])?.target;
    clear(chartBox, lineChart(series, {
      ...chartOptions(profileKey), height: 240, xMax: 100, xLabel: (i) => `${Math.round(i)} %`,
      band: profileKey === "knee" ? null : target || null,
    }).el);
  }
  const profileSel = h("div.segmented", PROFILE_KEYS[view].map((k) =>
    h("button", { class: k === profileKey ? "active" : "", onclick: (e) => {
      profileKey = k;
      profileSel.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === e.target));
      drawProfile();
    } }, t(`angle.${k}`))));

  const cast = castControl(players, "compare");
  clear(app,
    h("nav.crumbs",
      h("a", { href: "#/" }, t("nav.customers")),
      h("a", { href: `#/customers/${fitting.customer.id}` }, fmt.name(fitting.customer)),
      h("a", { href: `#/fittings/${fitting.id}` }, t("fitting.crumb", { date: fmt.date(fitting.date) })),
      h("span", t("compare.title"))),
    h("div.page-head",
      h("h1", t("compare.title")),
      h("a.btn", { href: `#/fittings/${fitting.id}` }, t("common.backToFitting"))),
    h(`div.compare-grid.n${players.length}`, tiles),
    controlBar(players, { onSync: syncAll, extra: [cast.el] }),
    h("section.card",
      h("h2", t("compare.metrics")),
      h("p.muted", t("compare.metricsHint")),
      metricsTable(visibleMetrics(cfg, fitting.bike_type), datas.map((d) => ({ label: d.video.label, summary: d.video.summary })),
        { delta: true, colors: vColors }),
      rear ? h("p.muted.small", t("video.rearHint")) : profileNote(cfg, fitting.bike_type)),
    h("section.card",
      h("div.card-head", h("h2", t("compare.profile")), profileSel),
      h("p.muted", t(rear ? "compare.profileHintRear" : "compare.profileHint")),
      chartBox),
  );
  drawProfile();
  syncAll();
  return () => { cast.destroy(); players.forEach((p) => p.destroy()); };
}
