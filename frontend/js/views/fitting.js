// Fitting workspace: bike, SMARTfit measurements, videos, result.
import { api } from "../api.js";
import { t } from "../i18n.js";
import { bikeProfiles, bikeTypeLabel } from "../bike.js";
import { GEO_KEYS, geoLegend, geoNum, geoPicture } from "../geometry.js";
import { clear, confirmDialog, debounce, fmt, formFields, h, parseNum, statusText, toast } from "../ui.js";

const PAYLOAD_KEYS = ["date", "fitter", "bike_brand", "bike_model", "bike_size", "bike_type",
  "goals", "notes", "recommendations", "measurements_before", "measurements_after"];

const bikeFields = (cfg, current) => {
  // bike types from the settings; a value that no longer exists stays selectable
  const opts = [["", ""], ...bikeProfiles(cfg).map((p) => [p.key, p.label])];
  if (current && !opts.some(([k]) => k === current)) opts.push([current, bikeTypeLabel(cfg, current)]);
  return [
    { key: "date", label: t("fitting.date"), type: "date" },
    { key: "fitter", label: t("fitting.fitter") },
    { key: "bike_type", label: t("fitting.bikeType"), type: "select", options: opts },
    { key: "bike_brand", label: t("fitting.brand") },
    { key: "bike_model", label: t("fitting.model") },
    { key: "bike_size", label: t("fitting.size") },
    { key: "goals", label: t("fitting.goals"), type: "textarea", wide: true },
  ];
};

export async function fittingView(app, id) {
  const [f, cfg] = await Promise.all([api.get(`/api/fittings/${id}`), api.config()]);
  const state = Object.fromEntries(PAYLOAD_KEYS.map((k) => [k, f[k]]));
  const selected = new Set();
  let videos = f.videos;
  const allowed = (purpose) => !f.consent || f.consent[purpose];   // no decision yet: only a notice
  const doneOf = (view) => videos.filter((v) => v.status === "done" && v.view === view);

  // ------------------------------------------------------------ save
  const saveState = h("span.save-state", "");
  const save = debounce(async () => {
    saveState.textContent = t("common.saving");
    try {
      await api.put(`/api/fittings/${id}`, state);
      saveState.textContent = `✓ ${t("common.saved")}`;
    } catch (e) {
      saveState.textContent = "";
      toast(t("common.saveFailed", { msg: e.message }), "error");
    }
  }, 700);
  const set = (k, v) => { state[k] = v; saveState.textContent = "…"; save(); };

  // ------------------------------------------------------------ measurements
  function measurementTable() {
    const deltas = {};
    const delta = (key) => {
      const a = parseNum(state.measurements_before[key]);
      const b = parseNum(state.measurements_after[key]);
      if (a == null || b == null) return "";
      const d = b - a;
      return d === 0 ? "±0" : (d > 0 ? "+" : "") + fmt.num(d, Number.isInteger(d) ? 0 : 1);
    };
    const input = (which, field) => h("input", {
      value: state[which][field.key] ?? "",
      inputmode: field.type === "text" ? undefined : "decimal",
      disabled: !allowed("smartfit"),
      oninput: (e) => {
        state[which] = { ...state[which], [field.key]: e.target.value };
        deltas[field.key].textContent = delta(field.key);
        set(which, state[which]);
        if (GEO_KEYS.includes(field.key)) drawGeometry();
      },
    });
    return h("table.measure",
      h("thead", h("tr", h("th", t("measure.field")), h("th", t("common.before")), h("th", t("common.after")), h("th", "Δ"))),
      cfg.measurements.groups.map((g) => h("tbody",
        h("tr.group", h("th", { colSpan: 4 }, g.label)),
        g.fields.map((fl) => h("tr",
          h("td", geoNum(fl.key), fl.label, fl.unit ? h("small", ` (${fl.unit})`) : ""),
          h("td", input("measurements_before", fl)),
          h("td", input("measurements_after", fl)),
          h("td.delta", (deltas[fl.key] = h("span", fl.type === "text" ? "" : delta(fl.key)))))))));
  }
  const measureBox = h("div.table-scroll", measurementTable());
  const copyBefore = async () => {
    const hasAfter = Object.values(state.measurements_after || {}).some((v) => v);
    if (hasAfter && !(await confirmDialog(t("measure.confirmOverwrite"), t("common.overwrite")))) return;
    set("measurements_after", { ...state.measurements_before });
    clear(measureBox, measurementTable());
    drawGeometry();
  };

  // drawing of the seat position, updated while typing
  const geoPic = geoPicture("");
  const drawGeometry = debounce(async () => {
    try {
      const r = await api.post("/api/geometry", { before: state.measurements_before, after: state.measurements_after });
      geoPic.innerHTML = r.svg;
    } catch { /* the drawing is only an aid */ }
  }, 300);
  drawGeometry();
  drawGeometry.flush();

  // ------------------------------------------------------------ videos
  const grid = h("div.video-grid");
  const compareBtn = h("button.btn.primary", { onclick: () => compare([...selected]) }, t("videos.compare"));
  const labelIn = h("input", { placeholder: t("videos.labelPlaceholder") });
  const notesIn = h("input", { placeholder: t("videos.changePlaceholder") });
  const progress = h("div.upload-progress", { hidden: true }, h("div.bar"), h("span"));

  const fileInput = (capture) => {
    const inp = h("input", { type: "file", accept: "video/*", hidden: true, onchange: () => upload(inp) });
    if (capture) inp.setAttribute("capture", "environment");
    return inp;
  };
  const camInput = fileInput(true);
  const libInput = fileInput(false);
  // side and rear view are separate lists; the chosen one is kept while working on the fitting
  const viewKey = `bikefit.view.${id}`;
  let view = sessionStorage.getItem(viewKey) === "rear" ? "rear" : "side";
  const ofView = () => videos.filter((v) => v.view === view);
  const sameView = () => ofView().length;
  const defaultLabel = () => (sameView() ? t("videos.adjustmentN", { n: sameView() }) : t("videos.baseline"));
  const tip = h("p.hint", t("videos.tip"));
  tip.textContent = t(view === "rear" ? "videos.tipRear" : "videos.tip");
  const viewSel = h("div.segmented.view-tabs", ["side", "rear"].map((k) => h("button", {
    type: "button", "data-view": k, class: k === view ? "active" : "", onclick: () => {
      view = k;
      sessionStorage.setItem(viewKey, k);
      viewSel.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.view === k));
      tip.textContent = t(k === "rear" ? "videos.tipRear" : "videos.tip");
      selected.clear();
      renderVideos();
    } })));
  const updateTabs = () => viewSel.querySelectorAll("button").forEach((b) => {
    const n = videos.filter((v) => v.view === b.dataset.view).length;
    b.textContent = n ? `${t(`view.${b.dataset.view}`)} (${n})` : t(`view.${b.dataset.view}`);
  });

  async function upload(inp) {
    const file = inp.files[0];
    inp.value = "";
    if (!file) return;
    progress.hidden = false;
    const bar = progress.querySelector(".bar"), txt = progress.querySelector("span");
    try {
      await api.upload(id, file, { label: labelIn.value.trim() || defaultLabel(), notes: notesIn.value, view }, (p) => {
        bar.style.width = `${p * 100}%`;
        txt.textContent = t("videos.uploading", { p: Math.round(p * 100) });
      });
      labelIn.value = notesIn.value = "";
      toast(t("videos.uploaded"));
      await refreshVideos();
    } catch (e) {
      toast(t("videos.uploadFailed", { msg: e.message }), "error");
    } finally {
      progress.hidden = true;
      bar.style.width = "0";
    }
  }

  function videoCard(v) {
    const done = v.status === "done";
    const check = h("input", {
      type: "checkbox", checked: selected.has(v.id), disabled: !done,
      onchange: (e) => { e.target.checked ? selected.add(v.id) : selected.delete(v.id); updateCompare(); },
    });
    return h(`div.video-card.${v.status}`,
      h(done ? "a.thumb" : "div.thumb", done ? { href: `#/videos/${v.id}` } : {},
        v.has_thumb ? h("img", { src: `/api/videos/${v.id}/thumb.jpg?${v.progress}`, alt: "", loading: "lazy" }) : h("div.thumb-ph", "🎥"),
        h("span.step", v.step === 0 ? t("videos.start") : `#${v.step}`),
        v.status === "processing" || v.status === "queued"
          ? h("div.progress", h("div", { style: { width: `${(v.progress || 0) * 100}%` } })) : null),
      h("div.body",
        h("strong", v.label),
        v.notes ? h("small", v.notes) : null,
        h(`small.status.${v.status}`, statusText(v), v.status === "error" ? `: ${v.error}` : ""),
        h("div.row",
          h("label.check", check, ` ${t("videos.select")}`),
          v.status === "error" && h("button.btn.small", { onclick: () => reanalyze(v.id) }, t("videos.reanalyze")))));
  }

  function renderVideos() {
    clear(grid, ofView().length ? ofView().map(videoCard) : h("div.empty", h("p", t(view === "rear" ? "videos.noneRear" : "videos.none"))));
    updateTabs();
    updateCompare();
    updateLabel();
  }
  function updateLabel() {
    labelIn.placeholder = sameView() ? t("videos.labelPlaceholderN", { n: sameView() }) : t("videos.baseline");
  }
  function updateCompare() {
    for (const vid of [...selected]) if (!videos.some((v) => v.id === vid && v.status === "done")) selected.delete(vid);
    compareBtn.disabled = selected.size < 2;
    compareBtn.textContent = selected.size >= 2 ? t("videos.compareN", { n: selected.size }) : t("videos.compareHint");
  }
  function compare(ids) {
    if (ids.length > 4) return toast(t("videos.max4"), "error");
    if (new Set(ids.map((i) => videos.find((v) => v.id === i).view)).size > 1) return toast(t("videos.sameView"), "error");
    location.hash = `#/compare/${ids.join(",")}`;
  }
  const compareFirstLast = () => {
    const done = doneOf(view);
    if (done.length < 2) return toast(t("videos.need2"), "error");
    compare([done[0].id, done.at(-1).id]);
  };
  async function reanalyze(vid) {
    await api.post(`/api/videos/${vid}/reanalyze`);
    refreshVideos();
  }
  async function refreshVideos() {
    videos = await api.get(`/api/fittings/${id}/videos`);
    renderVideos();
  }
  const poll = setInterval(() => {
    if (videos.some((v) => v.status === "queued" || v.status === "processing")) refreshVideos().catch(() => {});
  }, 2000);

  async function removeFitting() {
    if (!(await confirmDialog(t("fitting.confirmDelete")))) return;
    await api.del(`/api/fittings/${id}`);
    location.hash = `#/customers/${f.customer_id}`;
  }

  // ------------------------------------------------------------ layout
  const c = f.customer;
  clear(app,
    h("nav.crumbs",
      h("a", { href: "#/" }, t("nav.customers")),
      h("a", { href: `#/customers/${c.id}` }, fmt.name(c)),
      h("span", t("fitting.crumb", { date: fmt.date(f.date) }))),
    h("div.page-head",
      h("div", h("h1", fmt.name(c)), h("p.muted", t("fitting.of", { date: fmt.date(f.date) }), " ", saveState)),
      h("a.btn.primary", { href: `#/report/${id}` }, t("fitting.report"))),

    !f.consent && h("div.notice.row", h("span.grow", t("consent.fittingMissing")),
      h("a.btn.small", { href: `#/customers/${c.id}` }, t("consent.toCustomer"))),

    h("section.card",
      h("h2", h("span.sec-num", "1"), t("fitting.secBike")),
      h("div.form-grid", formFields(bikeFields(cfg, state.bike_type), state, set))),

    h("section.card",
      h("div.card-head",
        h("h2", h("span.sec-num", "2"), t("fitting.secMeasure")),
        h("button.btn.small", { onclick: copyBefore, disabled: !allowed("smartfit") }, t("measure.copy"))),
      !allowed("smartfit") && h("div.notice", t("consent.noSmartfit")),
      h("div.geo-box",
        geoPic,
        h("div", h("h3", t("geo.title")), geoLegend(cfg, true), h("p.small.muted", t("geo.hint")))),
      h("p.muted", t("measure.hint")),
      measureBox),

    h("section.card",
      h("h2", h("span.sec-num", "3"), t("fitting.secVideos")),
      h("div.row.wrap.view-row", h("span.muted.small", t("view.label")), viewSel),
      allowed("video") ? h("div.recorder",
        h("div.form-grid.tight",
          h("label.field", h("span", t("videos.label")), labelIn),
          h("label.field", h("span", t("videos.change")), notesIn)),
        h("div.actions",
          h("button.btn.primary.big", { onclick: () => camInput.click() }, t("videos.record")),
          h("button.btn.big", { onclick: () => libInput.click() }, t("videos.library")),
          camInput, libInput),
        tip,
        progress) : h("div.notice", t("consent.noVideo")),
      grid,
      h("div.actions",
        h("button.btn", { onclick: compareFirstLast }, t("videos.firstVsLast")),
        compareBtn)),

    h("section.card",
      h("h2", h("span.sec-num", "4"), t("fitting.secResult")),
      h("div.form-grid", formFields([
        { key: "recommendations", label: t("fitting.recommendations"), type: "textarea", rows: 6, wide: true },
        { key: "notes", label: t("fitting.internalNotes"), type: "textarea", rows: 3, wide: true },
      ], state, set))),

    h("div.actions.page-foot",
      h("button.btn.danger.ghost", { onclick: removeFitting }, t("fitting.delete")),
      h("a.btn.primary.big", { href: `#/report/${id}` }, t("fitting.openReport"))),
  );
  renderVideos();

  return () => { clearInterval(poll); save.flush(); };
}
