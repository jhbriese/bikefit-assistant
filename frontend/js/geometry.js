// Geometry drawing with the SMARTfit measuring points (drawn by the server: backend/app/geometry.py).
import { t } from "./i18n.js";
import { h } from "./ui.js";

export const GEO_KEYS = ["sf_seat_height", "sf_saddle_position", "sf_seat_length", "sf_bar_height"];

/** Number of the measuring point of a field (badge as in the drawing), or null. */
export function geoNum(key) {
  const n = GEO_KEYS.indexOf(key) + 1;
  return n ? h("span.geo-num", String(n)) : null;
}

/** Names and explanations of the measuring points (labels of the fields: "Name (explanation)"). */
export function geoLegend(cfg, dashed) {
  const fields = Object.fromEntries(cfg.measurements.groups.flatMap((g) => g.fields).map((f) => [f.key, f]));
  return h("div.geo-legend",
    h("ol", GEO_KEYS.filter((k) => fields[k]).map((k) => {
      const m = /^(.*?)\s*\((.*)\)\s*$/.exec(fields[k].label);
      return h("li", geoNum(k), h("div", h("strong", m ? m[1] : fields[k].label), m ? h("small", m[2]) : null));
    })),
    dashed && h("p.small.muted", t("geo.before")));
}

/** Container for a server-made SVG (only numbers and fixed markup). */
export function geoPicture(svg) {
  const el = h("div.geo-pic");
  el.innerHTML = svg || "";
  return el;
}
