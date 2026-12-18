// Abschlussbericht für den Kunden (druckbar / als PDF speicherbar).
import { api } from "../api.js";
import { lineChart } from "../chart.js";
import { clear, fmt, h, parseNum, rate } from "../ui.js";

export async function reportView(app, id) {
  const r = await api.get(`/api/fittings/${id}/report`);
  const { fitting: f, first, last, config: cfg } = r;
  const c = f.customer;
  const shop = cfg.shop;
  const css = getComputedStyle(document.documentElement);
  const beforeColor = css.getPropertyValue("--v1").trim();
  const afterColor = css.getPropertyValue("--v2").trim();

  // ------------------------------------------------------------ Vermessung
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

  // ------------------------------------------------------------ Winkel
  const metricRows = cfg.metrics.metrics.filter((m) => m.key !== "cadence").map((m) => {
    const a = first?.summary?.[m.key]?.mean, b = last?.summary?.[m.key]?.mean;
    if (a == null && b == null) return null;
    return h("tr",
      h("td", m.label),
      h("td.num.muted", m.target ? `${m.target[0]}–${m.target[1]}°` : ""),
      h(`td.num.val.${rate(a, m.target)}`, a == null ? "–" : `${fmt.num(a, 0)}°`),
      last ? h(`td.num.val.${rate(b, m.target)}`, b == null ? "–" : `${fmt.num(b, 0)}°`) : null,
      last ? h("td.num.delta", a != null && b != null ? `${b - a > 0 ? "+" : ""}${fmt.num(b - a, 0)}°` : "") : null);
  });

  const img = (e, title) => e?.image ? h("figure",
    h("img", { src: e.image, alt: title }),
    h("figcaption", h("strong", title), ` – ${e.label}`)) : null;

  const profile = (key, label) => {
    const series = [
      first?.profiles?.[key] && { label: "Vorher", color: beforeColor, values: first.profiles[key], dash: "6 4" },
      last?.profiles?.[key] && { label: "Nachher", color: afterColor, values: last.profiles[key] },
    ].filter(Boolean);
    if (!series.length) return null;
    return h("div.report-chart", h("h4", label),
      lineChart(series, { width: 440, height: 200, xMax: 100, xLabel: (i) => `${Math.round(i)} %` }).el);
  };

  const steps = r.steps.filter((s) => s.step > 0);
  const bike = [f.bike_type, f.bike_brand, f.bike_model, f.bike_size && `Gr. ${f.bike_size}`].filter(Boolean).join(" · ");

  const doc = h("article.report",
    h("header.report-head",
      h("div",
        h("h1", "Bike-Fitting Bericht"),
        h("p", h("strong", fmt.name(c)), ` · ${fmt.date(f.date)}`)),
      h("div.report-shop",
        shop.logo ? h("img", { src: shop.logo, alt: "" }) : null,
        h("div", h("strong", shop.name), h("small", shop.address)))),

    h("section.report-facts",
      fact("Fahrrad", bike || "–"),
      fact("Fitter", f.fitter || "–"),
      fact("Körpergröße", c.height_cm ? `${fmt.num(c.height_cm)} cm` : "–"),
      fact("Schrittlänge", c.inseam_cm ? `${fmt.num(c.inseam_cm, 1)} cm` : "–")),

    f.goals && h("section", h("h2", "Ausgangslage & Ziele"), h("p.pre", f.goals)),

    (first || last) && h("section.report-images",
      h("h2", "Sitzposition vorher / nachher"),
      h("div.figures", img(first, "Vorher"), img(last, "Nachher"))),

    metricRows.some(Boolean) && h("section",
      h("h2", "Gelenkwinkel"),
      h("table.report-table",
        h("thead", h("tr", h("th", "Winkel"), h("th.num", "Richtwert"), h("th.num", "Vorher"), last ? h("th.num", "Nachher") : null, last ? h("th.num", "Änderung") : null)),
        h("tbody", metricRows)),
      h("p.small.muted", "Mittelwerte über alle erfassten Kurbelumdrehungen, gemessen per Videoanalyse in der Seitenansicht. Richtwerte sind Orientierungswerte; die optimale Position hängt von Körperbau, Beweglichkeit und Zielen ab.")),

    (first?.profiles?.knee) && h("section.report-charts",
      h("h2", "Bewegungsablauf über eine Kurbelumdrehung"),
      h("div.charts", profile("knee", "Kniewinkel"), profile("hip", "Hüftwinkel"))),

    measureRows.length > 0 && h("section",
      h("h2", "Vermessung des Fahrrads (SMARTfit)"),
      h("table.report-table",
        h("thead", h("tr", h("th", "Maß"), h("th.num", "Vorher"), h("th.num", "Nachher"), h("th.num", "Änderung"))),
        h("tbody", measureRows))),

    steps.length > 0 && h("section",
      h("h2", "Durchgeführte Anpassungen"),
      h("ol.steps", steps.map((s) => h("li", h("strong", s.label), s.notes ? ` – ${s.notes}` : "")))),

    f.recommendations && h("section", h("h2", "Zusammenfassung & Empfehlungen"), h("p.pre", f.recommendations)),

    h("footer.report-foot",
      [shop.name, shop.address, shop.phone, shop.email, shop.website].filter(Boolean).join(" · ")),
  );

  clear(app,
    h("div.report-toolbar.no-print",
      h("a.btn", { href: `#/fittings/${id}` }, "← Zurück zum Fitting"),
      !last && h("span.muted", "Hinweis: Für den Vorher/Nachher-Vergleich werden mindestens zwei analysierte Videos benötigt."),
      h("button.btn.primary", { onclick: () => window.print() }, "Drucken / als PDF speichern")),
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
