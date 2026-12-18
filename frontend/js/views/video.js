// Einzelvideo analysieren: Overlay, Live-Winkel, Kennwerte, Zeitverlauf.
import { api } from "../api.js";
import { lineChart } from "../chart.js";
import { themeColors } from "../overlay.js";
import { AnalysisPlayer, loadVideoData } from "../player.js";
import { clear, confirmDialog, fmt, h, toast } from "../ui.js";
import { controlBar, metricsTable } from "./shared.js";

export async function videoView(app, id) {
  const [data, cfg] = await Promise.all([loadVideoData(id), api.config()]);
  const fitting = await api.get(`/api/fittings/${data.video.fitting_id}`);
  const player = new AnalysisPlayer(data);
  const colors = themeColors();
  const v = data.video;

  // ------------------------------------------------------------ Live-Winkel
  const live = {};
  const livePanel = h("div.live-angles", cfg.metrics.live_angles.map((a) =>
    h("div.live", { style: { "--c": colors[a.key] } }, h("span", a.label), (live[a.key] = h("strong", "–")))));
  const frameInfo = h("span.frame-info");

  // ------------------------------------------------------------ Verlauf
  const n = player.frameCount;
  const chart = lineChart([
    { label: "Knie", color: colors.knee, values: data.analysis.angles.knee },
    { label: "Hüfte", color: colors.hip, values: data.analysis.angles.hip },
    { label: "Fuß", color: colors.ankle, values: data.analysis.angles.ankle },
  ], {
    height: 180, xMax: n - 1,
    xLabel: (i) => `${(i / player.fps).toFixed(1)} s`,
    onClick: (i) => player.seekFrame(i),
  });

  player.onFrame((f) => {
    const a = player.anglesAt(f);
    for (const k in live) live[k].textContent = a[k] == null ? "–" : `${Math.round(a[k])}°`;
    frameInfo.textContent = `Bild ${f + 1} / ${n} · ${(f / player.fps).toFixed(2)} s`;
    chart.setCursor(f);
  });

  // ------------------------------------------------------------ Aktionen
  async function setSide(side) {
    try {
      await api.put(`/api/videos/${id}`, { side_override: side });
      toast(`Seite: ${side === "left" ? "links" : "rechts"}`);
      location.reload();
    } catch (e) { toast(e.message, "error"); }
  }
  async function useForReport() {
    await api.put(`/api/videos/${id}`, { report_frame: player.frame });
    reportInfo.textContent = `Berichtsbild: Bild ${player.frame + 1}`;
    toast("Bild für den Bericht gespeichert");
  }
  async function saveMeta() {
    await api.put(`/api/videos/${id}`, { label: labelIn.value, notes: notesIn.value });
    toast("Gespeichert");
  }
  async function remove() {
    if (!(await confirmDialog(`Video „${v.label}“ löschen?`))) return;
    await api.del(`/api/videos/${id}`);
    location.hash = `#/fittings/${v.fitting_id}`;
  }

  const repFrame = v.report_frame ?? data.analysis.report_frame;
  const reportInfo = h("small.muted", repFrame != null
    ? `Berichtsbild: Bild ${repFrame + 1}${v.report_frame == null ? " (automatisch, max. Kniestreckung)" : ""}` : "");
  const labelIn = h("input", { value: v.label });
  const notesIn = h("input", { value: v.notes || "", placeholder: "Was wurde geändert?" });
  const side = data.analysis.side;
  const lowDetect = data.analysis.detection_rate < 0.8;

  clear(app,
    h("nav.crumbs",
      h("a", { href: "#/" }, "Kunden"),
      h("a", { href: `#/customers/${fitting.customer.id}` }, fmt.name(fitting.customer)),
      h("a", { href: `#/fittings/${fitting.id}` }, `Fitting ${fmt.date(fitting.date)}`),
      h("span", v.label)),
    h("div.page-head",
      h("h1", v.label),
      h("div.actions",
        h("div.segmented",
          h("button", { class: side === "left" ? "active" : "", onclick: () => setSide("left") }, "Linke Seite"),
          h("button", { class: side === "right" ? "active" : "", onclick: () => setSide("right") }, "Rechte Seite")),
        h("a.btn", { href: `#/fittings/${fitting.id}` }, "Zurück zum Fitting"))),
    lowDetect && h("div.notice", `Person nur in ${Math.round(data.analysis.detection_rate * 100)} % der Bilder erkannt. Bessere Ergebnisse: seitliche Kamera, gute Beleuchtung, ruhiger Hintergrund.`),
    !data.analysis.cycles.length && h("div.notice", "Keine Kurbelumdrehungen erkannt – Kennwerte beziehen sich auf das gesamte Video."),
    h("div.analysis-layout",
      h("div.player-col",
        h("div.player-frame", player.el),
        controlBar([player], { extra: [h("button.btn", { onclick: useForReport }, "Bild für Bericht")] }),
        h("div.row.spread", frameInfo, reportInfo),
        h("div.card.chart-card", h("h3", "Winkelverlauf"), chart.el)),
      h("aside.side-col",
        livePanel,
        h("div.card",
          h("h3", "Kennwerte"),
          h("p.muted", `${data.analysis.cycles.length} Kurbelumdrehungen ausgewertet · Mittelwert ± Streuung`),
          metricsTable(cfg.metrics.metrics, [{ label: "Wert", summary: data.video.summary }], { showStd: true })),
        h("div.card",
          h("h3", "Video"),
          h("label.field", h("span", "Bezeichnung"), labelIn),
          h("label.field", h("span", "Änderung"), notesIn),
          h("div.actions",
            h("button.btn.danger.ghost", { onclick: remove }, "Löschen"),
            h("button.btn.primary", { onclick: saveMeta }, "Speichern"))))),
  );
  player.seekFrame(repFrame ?? 0);
  return () => player.destroy();
}
