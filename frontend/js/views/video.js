// Einzelvideo analysieren: Overlay, Live-Winkel, Kennwerte, Zeitverlauf.
import { api } from "../api.js";
import { lineChart } from "../chart.js";
import { t } from "../i18n/index.js";
import { themeColors } from "../overlay.js";
import { AnalysisPlayer, loadVideoData } from "../player.js";
import { clear, confirmDialog, fmt, h, toast } from "../ui.js";
import { LIVE_ANGLES, controlBar, metricsTable, visibleMetrics } from "./shared.js";

export async function videoView(app, id) {
  const [data, cfg] = await Promise.all([loadVideoData(id), api.config()]);
  const fitting = await api.get(`/api/fittings/${data.video.fitting_id}`);
  const player = new AnalysisPlayer(data);
  const colors = themeColors();
  const v = data.video;

  // ------------------------------------------------------------ Live-Winkel
  const live = {};
  const livePanel = h("div.live-angles", LIVE_ANGLES.map((k) =>
    h("div.live", { style: { "--c": colors[k] } }, h("span", t(`angle.${k}`)), (live[k] = h("strong", "–")))));
  const frameInfo = h("span.frame-info");

  // ------------------------------------------------------------ Verlauf
  const n = player.frameCount;
  const chart = lineChart([
    { label: t("angle.knee"), color: colors.knee, values: data.analysis.angles.knee },
    { label: t("angle.hip"), color: colors.hip, values: data.analysis.angles.hip },
    { label: t("angle.ankle"), color: colors.ankle, values: data.analysis.angles.ankle },
  ], {
    height: 180, xMax: n - 1,
    xLabel: (i) => `${fmt.num(i / player.fps, 1)} s`,
    onClick: (i) => player.seekFrame(i),
  });

  player.onFrame((f) => {
    const a = player.anglesAt(f);
    for (const k in live) live[k].textContent = a[k] == null ? "–" : `${Math.round(a[k])}°`;
    frameInfo.textContent = t("video.frameInfo", { f: f + 1, n, s: fmt.num(f / player.fps, 2) });
    chart.setCursor(f);
  });

  // ------------------------------------------------------------ Aktionen
  async function setSide(side) {
    try {
      await api.put(`/api/videos/${id}`, { side_override: side });
      toast(t(side === "left" ? "video.sideLeftSet" : "video.sideRightSet"));
      location.reload();
    } catch (e) { toast(e.message, "error"); }
  }
  async function useForReport() {
    await api.put(`/api/videos/${id}`, { report_frame: player.frame });
    reportInfo.textContent = t("video.reportFrame", { f: player.frame + 1 });
    toast(t("video.reportFrameSaved"));
  }
  async function saveMeta() {
    await api.put(`/api/videos/${id}`, { label: labelIn.value, notes: notesIn.value });
    toast(t("common.saved"));
  }
  async function reanalyze() {
    if (!(await confirmDialog(t("video.confirmReanalyze"), t("videos.reanalyze")))) return;
    await api.post(`/api/videos/${id}/reanalyze`);
    location.hash = `#/fittings/${v.fitting_id}`;
  }
  async function remove() {
    if (!(await confirmDialog(t("video.confirmDelete", { name: v.label })))) return;
    await api.del(`/api/videos/${id}`);
    location.hash = `#/fittings/${v.fitting_id}`;
  }

  const repFrame = v.report_frame ?? data.analysis.report_frame;
  const reportInfo = h("small.muted", repFrame != null
    ? t(v.report_frame == null ? "video.reportFrameAuto" : "video.reportFrame", { f: repFrame + 1 }) : "");
  const labelIn = h("input", { value: v.label });
  const notesIn = h("input", { value: v.notes || "", placeholder: t("videos.changePlaceholder") });
  const side = data.analysis.side;
  const lowDetect = data.analysis.detection_rate < 0.8;

  clear(app,
    h("nav.crumbs",
      h("a", { href: "#/" }, t("nav.customers")),
      h("a", { href: `#/customers/${fitting.customer.id}` }, fmt.name(fitting.customer)),
      h("a", { href: `#/fittings/${fitting.id}` }, t("fitting.crumb", { date: fmt.date(fitting.date) })),
      h("span", v.label)),
    h("div.page-head",
      h("h1", v.label),
      h("div.actions",
        h("div.segmented",
          h("button", { class: side === "left" ? "active" : "", onclick: () => setSide("left") }, t("video.sideLeft")),
          h("button", { class: side === "right" ? "active" : "", onclick: () => setSide("right") }, t("video.sideRight"))),
        h("a.btn", { href: `#/fittings/${fitting.id}` }, t("common.backToFitting")))),
    lowDetect && h("div.notice", t("video.lowDetection", { p: Math.round(data.analysis.detection_rate * 100) })),
    !data.analysis.cycles.length && h("div.notice", t("video.noCycles")),
    h("div.analysis-layout",
      h("div.player-col",
        h("div.player-frame", player.el),
        controlBar([player], { extra: [h("button.btn", { onclick: useForReport }, t("video.useForReport"))] }),
        h("div.row.spread", frameInfo, reportInfo),
        h("div.card.chart-card", h("h3", t("video.angleCourse")), chart.el)),
      h("aside.side-col",
        livePanel,
        h("div.card",
          h("h3", t("video.metrics")),
          h("p.muted", t("video.metricsHint", { n: data.analysis.cycles.length })),
          metricsTable(visibleMetrics(cfg), [{ label: t("video.value"), summary: data.video.summary }], { showStd: true })),
        h("div.card",
          h("h3", t("video.video")),
          h("label.field", h("span", t("videos.label")), labelIn),
          h("label.field", h("span", t("videos.change")), notesIn),
          h("div.actions",
            h("button.btn.danger.ghost", { onclick: remove }, t("common.delete")),
            h("button.btn", { onclick: reanalyze }, t("videos.reanalyze")),
            h("button.btn.primary", { onclick: saveMeta }, t("common.save")))))),
  );
  player.seekFrame(repFrame ?? 0);
  return () => player.destroy();
}
