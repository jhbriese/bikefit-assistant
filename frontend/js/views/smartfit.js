// Import a SMARTfit fitting report (PDF) as the start of a fitting – for a new or an existing customer.
// The server only reads the PDF for the preview; data is saved when the user imports it.
import { api } from "../api.js";
import { t } from "../i18n.js";
import { bikeProfiles } from "../bike.js";
import { clear, debounce, fmt, formFields, h, parseNum, toast } from "../ui.js";

/** Values of the report that belong to the customer {field: text key}. */
const CUSTOMER_KEYS = {
  first_name: "customer.firstName", last_name: "customer.lastName", birth_year: "customer.birthYear",
  height_cm: "customer.height", weight_kg: "customer.weight", inseam_cm: "customer.inseam",
  sternum_height_cm: "customer.sternum", arm_length_cm: "customer.arm", lower_leg_cm: "customer.lowerLeg",
  shoulder_width_cm: "customer.shoulderWidth", sit_bone_mm: "customer.sitBone",
};
const NAME_KEYS = ["first_name", "last_name", "birth_year"];
const SEAT_ROWS = [["before", "smartfit.before"], ["recommended", "smartfit.recommended"], ["after", "smartfit.after"]];

export async function smartfitView(app, cid) {
  const cfg = await api.config();
  const fixed = cid ? await api.get(`/api/customers/${cid}`) : null;
  const body = h("div");
  const fileIn = h("input", { type: "file", accept: ".pdf,application/pdf", hidden: true, onchange: () => read() });
  const chooseBtn = h("button.btn.primary.big", { type: "button", onclick: () => fileIn.click() }, t("smartfit.choose"));

  async function read() {
    const file = fileIn.files[0];
    fileIn.value = "";
    if (!file) return;
    clear(body, h("p.muted", t("smartfit.reading")));
    try {
      const data = await api.uploadFile("/api/smartfit/parse", file);
      chooseBtn.textContent = t("smartfit.otherFile");
      chooseBtn.classList.remove("primary");
      await preview(data, file.name);
    } catch (e) {
      clear(body);
      toast(e.message, "error");
    }
  }

  async function preview(data, filename) {
    const rep = data.customer, rf = data.fitting;
    const customers = new Map(fixed ? [[fixed.id, fixed]] : []);
    const load = async (id) => customers.get(id) ?? customers.set(id, await api.get(`/api/customers/${id}`)).get(id);
    const sameYear = data.matches.find((m) => m.birth_year === rep.birth_year);
    let target = fixed ? fixed.id : sameYear ? sameYear.id : "new";
    const values = { ...rep };
    const take = new Set();
    const fitting = {
      date: rf.date || new Date().toISOString().slice(0, 10), bike_type: rf.bike_type, bike_brand: "",
      bike_model: rf.bike_model, notes: rf.notes,
    };

    // ------------------------------------------------------------ customer
    const targetBox = h("div");
    const valuesBox = h("div");
    const startBtn = h("button.btn.primary.big", { type: "button", onclick: start }, t("smartfit.start"));
    const current = () => (target === "new" ? null : customers.get(target));
    const allowed = () => !current()?.consent || current().consent.smartfit;

    async function choose(id) {
      target = id;
      if (id !== "new") await load(id);
      renderValues();
    }
    const radio = (id, label, small) => h("label.choice",
      h("input", { type: "radio", name: "sf-target", checked: target === id, onchange: () => choose(id) }),
      h("span", h("strong", label), small && h("small", small)));
    const person = (c) => [c.birth_year && t("smartfit.born", { year: c.birth_year }), c.email].filter(Boolean).join(" · ");

    const results = h("div.choice-list");
    const search = h("input.search", { type: "search", placeholder: t("customers.search"), oninput: debounce(async () => {
      const q = search.value.trim();
      const rows = q ? (await api.get(`/api/customers?q=${encodeURIComponent(q)}`)).slice(0, 8) : [];
      clear(results, rows.map((c) => radio(c.id, fmt.name(c), person(c))));
    }, 250) });

    if (!fixed) {
      clear(targetBox, h("section.card",
        h("h2", t("smartfit.target")),
        data.matches.length > 0 && h("p.notice", t("smartfit.matchHint")),
        h("div.choice-list",
          radio("new", t("smartfit.newCustomer"), fmt.name(rep)),
          data.matches.map((m) => radio(m.id, t("smartfit.match", { name: fmt.name(m) }), person(m)))),
        h("details.sf-other", h("summary", t("smartfit.other")), search, results)));
      if (target !== "new") await load(target);
    }

    function renderValues() {
      const c = current();
      const ok = allowed();
      take.clear();
      for (const k of Object.keys(CUSTOMER_KEYS)) {
        if (!(k in rep)) continue;
        const isBody = !NAME_KEYS.includes(k);
        // an existing customer keeps the name unless it is missing; body values only with consent
        if (isBody ? ok : !c || c[k] == null || c[k] === "") take.add(k);
      }
      const shown = (v) => (v == null || v === "" ? "–" : typeof v === "number" ? fmt.input(v) : v);
      clear(valuesBox, h("section.card",
        h("h2", t("smartfit.values")),
        c && h("p.muted", t("smartfit.valuesHint")),
        !ok && h("div.notice", t("smartfit.declined")),
        h("div.table-scroll", h("table.measure.sf-values",
          h("thead", h("tr", h("th"), h("th", t("measure.field")), c && h("th", t("smartfit.stored")), h("th", t("smartfit.report")))),
          h("tbody", Object.entries(CUSTOMER_KEYS).filter(([k]) => k in rep).map(([k, key]) => {
            const locked = !ok && !NAME_KEYS.includes(k);
            return h("tr",
              h("td", h("input", { type: "checkbox", checked: take.has(k), disabled: locked, "aria-label": t(key),
                onchange: (e) => (e.target.checked ? take.add(k) : take.delete(k)) })),
              h("td", t(key)),
              c && h("td.muted", shown(c[k])),
              h("td", h("input", { value: shown(values[k]) === "–" ? "" : shown(values[k]), disabled: locked,
                inputmode: typeof rep[k] === "number" ? "decimal" : undefined,
                oninput: (e) => { values[k] = typeof rep[k] === "number" ? parseNum(e.target.value) : e.target.value; } })));
          }))))));
    }

    // ------------------------------------------------------------ fitting
    const opts = [["", ""], ...bikeProfiles(cfg).map((p) => [p.key, p.label])];
    const fields = Object.fromEntries(cfg.measurements.groups.flatMap((g) => g.fields).map((f) => [f.key, f]));
    const seatKeys = [...new Set(SEAT_ROWS.flatMap(([r]) => Object.keys(rf[r] || {})))];
    const fittingCard = h("section.card",
      h("h2", t("smartfit.fitting")),
      h("div.form-grid", formFields([
        { key: "date", label: t("fitting.date"), type: "date" },
        { key: "bike_type", label: t("fitting.bikeType"), type: "select", options: opts,
          hint: rf.bike_profile && t("smartfit.profile", { name: rf.bike_profile }) },
        { key: "bike_brand", label: t("fitting.brand") },
        { key: "bike_model", label: t("fitting.model") },
        { key: "notes", label: t("fitting.internalNotes"), type: "textarea", rows: 3, wide: true },
      ], fitting, (k, v) => (fitting[k] = v))),
      seatKeys.length > 0 && h("div.sf-seat",
        h("h3", t("smartfit.seat")),
        h("p.muted.small", t("smartfit.seatHint")),
        h("div.table-scroll", h("table.measure",
          h("thead", h("tr", h("th", t("measure.field")), SEAT_ROWS.map(([, key]) => h("th", t(key))))),
          h("tbody", seatKeys.map((k) => h("tr",
            h("td", fields[k]?.label || k, fields[k]?.unit ? h("small", ` (${fields[k].unit})`) : ""),
            SEAT_ROWS.map(([r]) => h("td.num", rf[r]?.[k] != null ? fmt.num(rf[r][k], 0) : "–")))))))));

    async function start() {
      if (target !== "new" && !customers.get(target)) return toast(t("smartfit.chooseCustomer"), "error");
      const measured = allowed();
      const seat = (r) => (measured ? Object.fromEntries(Object.entries(rf[r] || {}).map(([k, v]) => [k, String(v)])) : {});
      startBtn.disabled = true;
      try {
        const f = await api.post("/api/smartfit/import", {
          customer_id: target === "new" ? null : target,
          customer: Object.fromEntries([...take].map((k) => [k, values[k] ?? null])),
          fitting: { ...fitting, measurements_before: seat("before"), measurements_after: seat("after") },
        });
        toast(t("smartfit.done"));
        location.hash = `#/fittings/${f.id}`;
      } catch (e) {
        toast(e.message, "error");
        startBtn.disabled = false;
      }
    }

    renderValues();
    clear(body,
      h("p.muted.small", t("smartfit.file", { name: filename })),
      targetBox, valuesBox, fittingCard,
      h("div.actions.page-foot", startBtn));
  }

  clear(app,
    h("nav.crumbs",
      h("a", { href: "#/" }, t("nav.customers")),
      fixed && h("a", { href: `#/customers/${fixed.id}` }, fmt.name(fixed)),
      h("span", t("smartfit.import"))),
    h("div.page-head", h("h1", fixed ? `${t("smartfit.import")}: ${fmt.name(fixed)}` : t("smartfit.import"))),
    h("section.card",
      h("p.muted", t("smartfit.intro")),
      h("div.actions", chooseBtn, fileIn)),
    body);
}
