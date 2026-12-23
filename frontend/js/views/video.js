// Analyse a single video: overlay, live angles, metrics, angle curves.
import { api } from "../api.js";
import { castControl } from "../cast.js";
import { lineChart } from "../chart.js";
import { PoseEditor } from "../editor.js";
import { t } from "../i18n.js";
import { formatAngle, themeColors } from "../overlay.js";
import { AnalysisPlayer, loadVideoData } from "../player.js";
import { clear, confirmDialog, fmt, h, nav, toast } from "../ui.js";
import { angleHint, chartOptions, controlBar, liveAngles, metricsTable, profileNote, visibleMetrics } from "./shared.js";

export async function videoView(app, id) {
  // After saving corrections the view is rebuilt at the same frame.
  let cleanup = await build(app, id, {}, (o) => rebuild(o));
  async function rebuild(opts) {
    cleanup();
    cleanup = await build(app, id, opts, rebuild);
  }
  return () => cleanup();
}

/** opts: {frame, editScope} – initial frame and, if set, reopen edit mode */
async function build(app, id, opts, rebuild) {
  const [data, cfg] = await Promise.all([loadVideoData(id), api.config()]);
  const fitting = await api.get(`/api/fittings/${data.video.fitting_id}`);
  const player = new AnalysisPlayer(data);
  const colors = themeColors();
  const v = data.video;
  const rear = data.analysis.view === "rear";

  // ------------------------------------------------------------ live angles
  const live = {};
  const livePanel = h("div.live-angles", liveAngles(data.analysis).map((k) =>
    h("div.live", { style: { "--c": colors[k] }, title: angleHint(k) }, h("span", t(`angle.${k}`)), (live[k] = h("strong", "–")))));
  const frameInfo = h("span.frame-info");

  // ------------------------------------------------------------ angle curves
  const n = player.frameCount;
  const curves = rear ? ["pelvis", "shoulders"] : ["knee", "hip", "ankle"];
  const chart = lineChart(curves.map((k) => ({ label: t(`angle.${k}`), color: colors[k], values: data.analysis.angles[k] })), {
    ...chartOptions(curves[0]),
    height: 180, xMax: n - 1,
    xLabel: (i) => `${fmt.num(i / player.fps, 1)} s`,
    onClick: (i) => player.seekFrame(i),
  });

  player.onFrame((f) => {
    const a = player.anglesAt(f);
    for (const k in live) live[k].textContent = formatAngle(k, a[k]);
    frameInfo.textContent = t("video.frameInfo", { f: f + 1, n, s: fmt.num(f / player.fps, 2) });
    chart.setCursor(f);
  });

  // ------------------------------------------------------------ actions
  async function setView(view, side) {
    if (view === data.analysis.view && side === data.analysis.side) return;
    if (!(await mayDiscard())) return;
    try {
      await api.put(`/api/videos/${id}`, side ? { view, side_override: side } : { view });
      toast(t(rear || !side ? "view.changed" : side === "left" ? "video.sideLeftSet" : "video.sideRightSet"));
      await rebuild({});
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
    editor.discard();
    await api.post(`/api/videos/${id}/reanalyze`);
    location.hash = `#/fittings/${v.fitting_id}`;
  }
  async function remove() {
    if (!(await confirmDialog(t("video.confirmDelete", { name: v.label })))) return;
    editor.discard();
    await api.del(`/api/videos/${id}`);
    location.hash = `#/fittings/${v.fitting_id}`;
  }

  // ------------------------------------------------------------ correct points
  const corr = data.analysis.corrections || { offsets: 0, frames: 0 };
  let scope = opts.editScope || "video";
  const editor = new PoseEditor(player, () => updateEditBar(), () => mayDiscard());
  /** Unsaved corrections are only dropped after asking. */
  const mayDiscard = async () => !editor.pending || confirmDialog(t("edit.confirmLeave"), t("edit.leave"));
  const scopeSel = h("div.segmented",
    ["video", "frame"].map((s) => h("button", { type: "button", "data-scope": s, class: s === scope ? "active" : "", onclick: () => {
      scope = s;
      scopeSel.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.scope === s));
      scopeHint.textContent = t(`edit.scopeHint.${s}`);
    } }, t(`edit.scope.${s}`))));
  const scopeHint = h("small.muted", t(`edit.scopeHint.${scope}`));
  const saveBtn = h("button.btn.primary", { type: "button", disabled: true, onclick: saveEdits }, t("edit.save"));
  const discardBtn = h("button.btn", { type: "button", disabled: true, onclick: () => editor.discard() }, t("edit.discard"));
  const corrInfo = h("small.muted", corr.offsets || corr.frames ? t("edit.existing", { o: corr.offsets, f: corr.frames }) : "");
  const resetBtn = (corr.offsets || corr.frames) ? h("button.btn.ghost.danger", { type: "button", onclick: resetEdits }, t("edit.reset")) : null;
  const editBar = h("div.card.edit-bar", { hidden: true },
    h("div.row.spread",
      h("strong", t("edit.title")),
      h("button.btn.small", { type: "button", onclick: () => setEditing(false) }, t("edit.done"))),
    h("p.muted", t("edit.hint")),
    h("div.row.wrap", h("span", t("edit.scope")), scopeSel),
    scopeHint,
    h("div.actions", discardBtn, saveBtn),
    h("div.row.spread", corrInfo, resetBtn));
  const editBtn = h("button.btn", { type: "button", onclick: () => setEditing(!editor.active) }, t("edit.button"));

  async function setEditing(on) {
    if (!on && !(await mayDiscard())) return;
    if (on) editor.enable(); else editor.disable();
    editBar.hidden = !on;
    editBtn.classList.toggle("active", on);
    updateEditBar();
  }
  function updateEditBar() {
    const n = editor.pending ? Object.keys(editor.pending.points).length : 0;
    saveBtn.disabled = discardBtn.disabled = !n;
    nav.guard = n ? mayDiscard : null;   // asks before leaving the page
    saveBtn.textContent = n ? t("edit.saveN", { n }) : t("edit.save");
  }
  async function saveEdits() {
    const e = editor.pending;
    if (!e) return;
    saveBtn.disabled = true;
    try {
      await api.put(`/api/videos/${id}/corrections`, { scope, frame: e.frame, points: e.points });
      toast(t(scope === "video" ? "edit.savedVideo" : "edit.savedFrame"));
      editor.discard();   // saved
      await rebuild({ frame: e.frame, editScope: scope });
    } catch (ex) { toast(ex.message, "error"); updateEditBar(); }
  }
  async function resetEdits() {
    if (!(await confirmDialog(t("edit.confirmReset"), t("edit.reset")))) return;
    editor.discard();
    try {
      await api.del(`/api/videos/${id}/corrections`);
      toast(t("edit.resetDone"));
      await rebuild({ frame: player.frame, editScope: scope });
    } catch (ex) { toast(ex.message, "error"); }
  }

  const cast = castControl([player], "video");

  const repFrame = v.report_frame ?? data.analysis.report_frame;
  const reportInfo = h("small.muted", repFrame != null
    ? t(v.report_frame != null ? "video.reportFrame" : rear ? "video.reportFrameAutoRear" : "video.reportFrameAuto", { f: repFrame + 1 }) : "");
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
          h("button", { class: side === "left" ? "active" : "", onclick: () => setView("side", "left") }, t("video.sideLeft")),
          h("button", { class: side === "right" ? "active" : "", onclick: () => setView("side", "right") }, t("video.sideRight")),
          h("button", { class: rear ? "active" : "", onclick: () => setView("rear", null) }, t("view.rear"))),
        h("a.btn", { href: `#/fittings/${fitting.id}` }, t("common.backToFitting")))),
    lowDetect && h("div.notice", t("video.lowDetection", { p: Math.round(data.analysis.detection_rate * 100) })),
    !data.analysis.cycles.length && h("div.notice", t("video.noCycles")),
    h("div.analysis-layout",
      h("div.player-col",
        h("div.player-frame", player.el),
        controlBar([player], { extra: [editBtn, h("button.btn", { onclick: useForReport }, t("video.useForReport")), cast.el] }),
        editBar,
        h("div.row.spread", frameInfo, reportInfo),
        h("div.card.chart-card", h("h3", t("video.angleCourse")), chart.el)),
      h("aside.side-col",
        livePanel,
        h("div.card",
          h("h3", t("video.metrics")),
          h("p.muted", t("video.metricsHint", { n: data.analysis.cycles.length })),
          metricsTable(visibleMetrics(cfg, fitting.bike_type), [{ label: t("video.value"), summary: data.video.summary }], { showStd: true }),
          rear ? h("p.muted.small", t("video.rearHint")) : profileNote(cfg, fitting.bike_type)),
        h("div.card",
          h("h3", t("video.video")),
          h("label.field", h("span", t("videos.label")), labelIn),
          h("label.field", h("span", t("videos.change")), notesIn),
          h("div.actions",
            h("button.btn.danger.ghost", { onclick: remove }, t("common.delete")),
            h("button.btn", { onclick: reanalyze }, t("videos.reanalyze")),
            h("button.btn.primary", { onclick: saveMeta }, t("common.save")))))),
  );
  player.seekFrame(opts.frame ?? repFrame ?? 0);
  if (opts.editScope) setEditing(true);
  return () => { cast.destroy(); editor.destroy(); player.destroy(); };
}
