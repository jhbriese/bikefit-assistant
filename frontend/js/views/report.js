// Final report for the customer (printable / can be saved as PDF).
import { api } from "../api.js";
import { lineChart } from "../chart.js";
import { t } from "../i18n.js";
import { bikeTypeLabel } from "../bike.js";
import { clear, fmt, h, parseNum, rate } from "../ui.js";
import { fitLogo, isDefaultLogo, logoSrc } from "../shell.js";
import { chartOptions, metricUnit, visibleMetrics } from "./shared.js";

export async function reportView(app, id) {
  const r = await api.get(`/api/fittings/${id}/report`);
  const { fitting: f, first, last, rear_first: rearFirst, rear_last: rearLast, config: cfg } = r;
  const c = f.customer;
  const shop = cfg.shop;
  const css = getComputedStyle(document.documentElement);
  const beforeColor = css.getPropertyValue("--v1").trim();
  const afterColor = css.getPropertyValue("--v2").trim();

  // ------------------------------------------------------------ measurements
  const mb = f.measurements_before || {}, ma = f.measurements_after || {};
  const measureRows = cfg.measurements.groups.flatMap((g) => g.fields
    .filter((fl) => mb[fl.key] || ma[fl.key])
    .map((fl) => {
      const a = parseNum(mb[fl.key]), b = parseNum(ma[fl.key]);
      const d = a != null && b != null ? b - a : null;
      return h("tr",
        h("td", fl.label),
        h("td.num", fmtM(mb[fl.key], fl.unit)),
        h("td.num", fmtM(ma[fl.key], fl.unit)),
        h(`td.num.delta${d ? ".changed" : ""}`, d == null ? "" : d === 0 ? "–" : `${d > 0 ? "+" : ""}${fmt.num(d, Number.isInteger(d) ? 0 : 1)} ${fl.unit}`));
    }));

  // ------------------------------------------------------------ angles
  const rowsFor = (one, two, digits) => visibleMetrics(cfg, f.bike_type).filter((m) => m.key !== "cadence").map((m) => {
    const a = one?.summary?.[m.key]?.mean, b = two?.summary?.[m.key]?.mean;
    if (a == null && b == null) return null;
    const unit = metricUnit(m);
    const val = (v) => (v == null ? "–" : `${fmt.num(v, digits)}${unit}`);
    return h("tr",
      h("td", m.label),
      h("td.num.muted", m.target ? `${m.target[0]}–${m.target[1]}${unit}` : ""),
      h(`td.num.val.${rate(a, m.target)}`, val(a)),
      two ? h(`td.num.val.${rate(b, m.target)}`, val(b)) : null,
      two ? h("td.num.delta", a != null && b != null ? `${b - a > 0 ? "+" : ""}${val(b - a)}` : "") : null);
  });
  const metricRows = rowsFor(first, last, 0);
  const rearRows = rowsFor(rearFirst, rearLast, 1);
  const metricTable = (rows, two) => {
    const target = rows.some((x) => x?.children[1].textContent);
    if (!target) rows.forEach((x) => x?.children[1].remove());
    return h("table.report-table",
      h("thead", h("tr", h("th", t("report.angle")), target ? h("th.num", t("report.guide")) : null, h("th.num", t("common.before")),
        two ? h("th.num", t("common.after")) : null, two ? h("th.num", t("report.change")) : null)),
      h("tbody", rows));
  };

  const img = (e, title) => e?.image ? h("figure",
    h("img", { src: e.image, alt: title }),
    h("figcaption", h("strong", title), ` – ${e.label}`)) : null;

  const profile = (key, label, one = first, two = last) => {
    const series = [
      one?.profiles?.[key] && { label: t("common.before"), color: beforeColor, values: one.profiles[key], dash: "6 4" },
      two?.profiles?.[key] && { label: t("common.after"), color: afterColor, values: two.profiles[key] },
    ].filter(Boolean);
    if (!series.length) return null;
    return h("div.report-chart", h("h4", label),
      lineChart(series, { ...chartOptions(key), width: 440, height: 200, xMax: 100, xLabel: (i) => `${Math.round(i)} %` }).el);
  };

  // the same adjustment filmed from both sides is listed once
  const steps = r.steps.filter((s, i, all) => s.step > 0
    && all.findIndex((x) => x.step > 0 && x.label === s.label && x.notes === s.notes) === i);
  const bike = [bikeTypeLabel(cfg, f.bike_type), f.bike_brand, f.bike_model, f.bike_size && t("report.size", { s: f.bike_size })]
    .filter(Boolean).join(" · ");

  const doc = h("article.report",
    h("header.report-head",
      h("div",
        h("h1", t("report.title")),
        h("p", h("strong", fmt.name(c)), ` · ${fmt.date(f.date)}`)),
      h("div.report-shop",
        fitLogo(h("img", { src: logoSrc(shop), alt: "", class: isDefaultLogo(shop) ? "wordmark" : "" }), "light"),
        h("div", h("strong", shop.name), h("small", shop.address)))),

    h("section.report-facts",
      fact(t("report.bike"), bike || "–"),
      fact(t("fitting.fitter"), f.fitter || "–"),
      fact(t("report.height"), c.height_cm ? `${fmt.num(c.height_cm)} cm` : "–"),
      fact(t("report.inseam"), c.inseam_cm ? `${fmt.num(c.inseam_cm, 1)} cm` : "–")),

    f.goals && h("section", h("h2", t("report.goals")), h("p.pre", f.goals)),

    (first || last) && h("section.report-images",
      h("h2", t("report.position")),
      h("div.figures", img(first, t("common.before")), img(last, t("common.after")))),

    metricRows.some(Boolean) && h("section",
      h("h2", t("report.angles")),
      metricTable(metricRows, last),
      h("p.small.muted", t("report.anglesNote"))),

    (first?.profiles?.knee) && h("section.report-charts",
      h("h2", t("report.profile")),
      h("div.charts", profile("knee", t("report.kneeAngle")), profile("hip", t("report.hipAngle")))),

    rearFirst && h("section.report-images",
      h("h2", t("report.rear")),
      h("div.figures", img(rearFirst, t("common.before")), img(rearLast, t("common.after")))),
    rearRows.some(Boolean) && h("section",
      metricTable(rearRows, rearLast),
      h("p.small.muted", t("report.rearNote"))),
    rearFirst?.profiles?.pelvis && h("section.report-charts",
      h("div.charts", profile("pelvis", `${t("report.pelvisTilt")} (${t("compare.profileHintRear")})`, rearFirst, rearLast),
        profile("sway", `${t("angle.sway")} (${t("unit.hipWidth")})`, rearFirst, rearLast))),

    measureRows.length > 0 && h("section",
      h("h2", t("report.measurements")),
      h("table.report-table",
        h("thead", h("tr", h("th", t("measure.field")), h("th.num", t("common.before")), h("th.num", t("common.after")), h("th.num", t("report.change")))),
        h("tbody", measureRows))),

    steps.length > 0 && h("section",
      h("h2", t("report.adjustments")),
      h("ol.steps", steps.map((s) => h("li", h("strong", s.label), s.notes ? ` – ${s.notes}` : "")))),

    f.recommendations && h("section", h("h2", t("report.recommendations")), h("p.pre", f.recommendations)),

    h("footer.report-foot",
      [shop.name, shop.address, shop.phone, shop.email, shop.website].filter(Boolean).join(" · ")),
  );

  clear(app,
    h("div.report-toolbar.no-print",
      h("a.btn", { href: `#/fittings/${id}` }, `← ${t("common.backToFitting")}`),
      !last && !rearLast && h("span.muted", t("report.need2")),
      h("button.btn.primary", { onclick: () => window.print() }, t("report.print"))),
    doc);
}

function fact(label, value) {
  return h("div.fact", h("small", label), h("strong", value));
}

function fmtM(v, unit) {
  if (v == null || v === "") return "–";
  const n = parseNum(v);
  return n == null ? String(v) : `${fmt.num(n, Number.isInteger(n) ? 0 : 1)} ${unit}`.trim();
}
