// Edit customer data and list the customer's fittings.
import { api } from "../api.js";
import { getLang, t } from "../i18n.js";
import { clear, confirmTyped, fmt, formFields, h, toast } from "../ui.js";
import { consentCard } from "./consent.js";

/** Measurements taken with SMARTfit {field: text key}; locked if the customer declined them. */
const body = (measured, keys) => Object.entries(keys).map(([key, k]) => ({
  key, label: t(`customer.${k}`), hint: t(`customer.${k}.hint`), type: "number", disabled: !measured,
}));

const EXTENDED = { hip_height_cm: "hip", knee_height_cm: "knee", ankle_height_cm: "ankle", upper_arm_cm: "upperArm", forearm_cm: "forearm" };

/** Extended points only if switched on in the settings or if values have already been entered. */
const fields = (measured, extended) => [
  { key: "first_name", label: t("customer.firstName") },
  { key: "last_name", label: t("customer.lastName") },
  { key: "email", label: t("customer.email"), type: "email" },
  { key: "phone", label: t("customer.phone"), type: "tel" },
  { key: "birth_year", label: t("customer.birthYear"), type: "number" },
  { heading: t("customer.bodyBasic"), hint: measured ? t("customer.bodyHint") : t("consent.noSmartfit") },
  { key: "height_cm", label: t("customer.height"), type: "number", hint: t("customer.height.hint") },
  { key: "weight_kg", label: t("customer.weight"), type: "number" },
  { key: "inseam_cm", label: t("customer.inseam"), type: "number", hint: t("customer.inseam.hint") },
  ...body(measured, { sternum_height_cm: "sternum", arm_length_cm: "arm", lower_leg_cm: "lowerLeg",
    shoulder_width_cm: "shoulderWidth", sit_bone_mm: "sitBone" }),
  ...(extended ? [{ heading: t("customer.bodyExtended"), hint: t("customer.bodyExtendedHint") }, ...body(measured, EXTENDED)] : []),
  { heading: t("customer.remarks") },
  { key: "notes", label: t("customer.notes"), type: "textarea", wide: true },
];

export async function customerView(app, id) {
  const isNew = id === "new";
  const [c, cfg] = await Promise.all([isNew ? {} : api.get(`/api/customers/${id}`), api.config()]);
  const FIELDS = fields(!c.consent || c.consent.smartfit, cfg.extended_body || Object.keys(EXTENDED).some((k) => c[k] != null));
  const data = Object.fromEntries(FIELDS.filter((f) => f.key).map((f) => [f.key, c[f.key] ?? (f.type === "number" ? null : "")]));

  async function save() {
    try {
      if (isNew) {
        const created = await api.post("/api/customers", data);
        toast(t("customer.created"));
        location.hash = `#/customers/${created.id}`;
      } else {
        await api.put(`/api/customers/${id}`, data);
        toast(t("common.saved"));
      }
    } catch (e) { toast(e.message, "error"); }
  }

  async function newFitting() {
    try {
      const f = await api.post(`/api/customers/${id}/fittings`, {});
      location.hash = `#/fittings/${f.id}`;
    } catch (e) { toast(e.message, "error"); }
  }

  async function remove() {
    if (!(await confirmTyped(t("customer.confirmDelete", { name: fmt.name(c) }), fmt.name(c), t("customer.delete")))) return;
    try {
      await api.del(`/api/customers/${id}`);
      toast(t("customer.deleted"));
      location.hash = "#/";
    } catch (e) { toast(e.message, "error"); }
  }

  const form = h("form.card.form-grid", { onsubmit: (e) => { e.preventDefault(); save(); } },
    formFields(FIELDS, data, (k, v) => (data[k] = v)),
    h("div.actions.wide",
      !isNew && h("button.btn.danger.ghost", { type: "button", onclick: remove }, t("customer.delete")),
      h("button.btn.primary", { type: "submit" }, isNew ? t("customer.create") : t("common.save"))));

  clear(app,
    h("nav.crumbs", h("a", { href: "#/" }, t("nav.customers")), h("span", isNew ? t("customer.newTitle") : fmt.name(c))),
    h("div.page-head",
      h("h1", isNew ? t("customer.newTitle") : fmt.name(c)),
      !isNew && h("div.actions",
        h("a.btn", { href: `#/import/${id}` }, t("smartfit.import")),
        h("button.btn.primary", { onclick: newFitting }, t("customer.startFitting")))),
    !isNew && h("section",
      h("h2", t("customer.fittings")),
      c.fittings.length
        ? h("div.list", c.fittings.map((f) => h("a.list-item", { href: `#/fittings/${f.id}` },
            h("div.grow",
              h("strong", t("fitting.of", { date: fmt.date(f.date) })),
              h("small", [f.bike_brand, f.bike_model, f.bike_size].filter(Boolean).join(" ") || t("customer.noBike"))),
            h("span.badge", t("customer.videos", { n: f.video_count })))))
        : h("p.muted", t("customer.noFitting"))),
    h("section", h("h2", t("customer.data")), form),
    !isNew && await consentCard(id, c),
    !isNew && h("section.card",
      h("h2", t("customer.export")),
      h("p.muted", t("customer.exportHint")),
      h("div.actions", h("a.btn", { href: `/api/customers/${id}/export?lang=${getLang()}`, download: "" }, t("customer.export")))),
  );
  if (isNew) form.querySelector("input").focus();
}
