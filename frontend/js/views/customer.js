// Kundendaten bearbeiten und Fittings des Kunden.
import { api } from "../api.js";
import { clear, confirmDialog, fmt, formFields, h, toast } from "../ui.js";

const FIELDS = [
  { key: "first_name", label: "Vorname" },
  { key: "last_name", label: "Nachname" },
  { key: "email", label: "E-Mail", type: "email" },
  { key: "phone", label: "Telefon", type: "tel" },
  { key: "birth_year", label: "Geburtsjahr", type: "number" },
  { key: "height_cm", label: "Körpergröße (cm)", type: "number" },
  { key: "inseam_cm", label: "Schrittlänge (cm)", type: "number" },
  { key: "weight_kg", label: "Gewicht (kg)", type: "number" },
  { key: "notes", label: "Beschwerden, Verletzungen, Besonderheiten", type: "textarea", wide: true },
];

export async function customerView(app, id) {
  const isNew = id === "new";
  const c = isNew ? {} : await api.get(`/api/customers/${id}`);
  const data = Object.fromEntries(FIELDS.map((f) => [f.key, c[f.key] ?? (f.type === "number" ? null : "")]));

  async function save() {
    try {
      if (isNew) {
        const created = await api.post("/api/customers", data);
        toast("Kunde angelegt");
        location.hash = `#/customers/${created.id}`;
      } else {
        await api.put(`/api/customers/${id}`, data);
        toast("Gespeichert");
      }
    } catch (e) { toast(e.message, "error"); }
  }

  async function newFitting() {
    const f = await api.post(`/api/customers/${id}/fittings`, {});
    location.hash = `#/fittings/${f.id}`;
  }

  async function remove() {
    if (!(await confirmDialog(`Kunde „${fmt.name(c)}“ mit allen Fittings und Videos löschen?`))) return;
    await api.del(`/api/customers/${id}`);
    location.hash = "#/";
  }

  const form = h("form.card.form-grid", { onsubmit: (e) => { e.preventDefault(); save(); } },
    formFields(FIELDS, data, (k, v) => (data[k] = v)),
    h("div.actions.wide",
      !isNew && h("button.btn.danger.ghost", { type: "button", onclick: remove }, "Kunde löschen"),
      h("button.btn.primary", { type: "submit" }, isNew ? "Kunde anlegen" : "Speichern")));

  clear(app,
    h("nav.crumbs", h("a", { href: "#/" }, "Kunden"), h("span", isNew ? "Neuer Kunde" : fmt.name(c))),
    h("div.page-head",
      h("h1", isNew ? "Neuer Kunde" : fmt.name(c)),
      !isNew && h("button.btn.primary", { onclick: newFitting }, "+ Neues Fitting starten")),
    !isNew && h("section",
      h("h2", "Fittings"),
      c.fittings.length
        ? h("div.list", c.fittings.map((f) => h("a.list-item", { href: `#/fittings/${f.id}` },
            h("div.grow",
              h("strong", `Fitting vom ${fmt.date(f.date)}`),
              h("small", [f.bike_brand, f.bike_model, f.bike_size].filter(Boolean).join(" ") || "Fahrrad noch nicht erfasst")),
            h("span.badge", `${f.video_count} Videos`))))
        : h("p.muted", "Noch kein Fitting.")),
    h("section", h("h2", "Kundendaten"), form),
  );
  if (isNew) form.querySelector("input").focus();
}
