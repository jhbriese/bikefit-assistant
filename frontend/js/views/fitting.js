// Fitting-Arbeitsbereich: Fahrrad, SMARTfit-Vermessung, Videos, Ergebnis.
import { api } from "../api.js";
import { clear, confirmDialog, debounce, fmt, formFields, h, parseNum, statusText, toast } from "../ui.js";

const BIKE_TYPES = ["", "Rennrad", "Gravel", "Mountainbike", "Triathlon / Zeitfahren", "Trekking / City", "E-Bike", "Sonstiges"];

const BIKE_FIELDS = [
  { key: "date", label: "Datum", type: "date" },
  { key: "fitter", label: "Fitter" },
  { key: "bike_type", label: "Radtyp", type: "select", options: BIKE_TYPES },
  { key: "bike_brand", label: "Marke" },
  { key: "bike_model", label: "Modell" },
  { key: "bike_size", label: "Rahmengröße" },
  { key: "goals", label: "Ziele & Beschwerden des Kunden", type: "textarea", wide: true },
];

const PAYLOAD_KEYS = ["date", "fitter", "bike_brand", "bike_model", "bike_size", "bike_type",
  "goals", "notes", "recommendations", "measurements_before", "measurements_after"];

export async function fittingView(app, id) {
  const [f, cfg] = await Promise.all([api.get(`/api/fittings/${id}`), api.config()]);
  const state = Object.fromEntries(PAYLOAD_KEYS.map((k) => [k, f[k]]));
  const selected = new Set();
  let videos = f.videos;

  // ------------------------------------------------------------ Speichern
  const saveState = h("span.save-state", "");
  const save = debounce(async () => {
    saveState.textContent = "Speichert …";
    try {
      await api.put(`/api/fittings/${id}`, state);
      saveState.textContent = "✓ Gespeichert";
    } catch (e) {
      saveState.textContent = "";
      toast(`Speichern fehlgeschlagen: ${e.message}`, "error");
    }
  }, 700);
  const set = (k, v) => { state[k] = v; saveState.textContent = "…"; save(); };

  // ------------------------------------------------------------ Vermessung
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
      oninput: (e) => {
        state[which] = { ...state[which], [field.key]: e.target.value };
        deltas[field.key].textContent = delta(field.key);
        set(which, state[which]);
      },
    });
    return h("table.measure",
      h("thead", h("tr", h("th", "Maß"), h("th", "Vorher"), h("th", "Nachher"), h("th", "Δ"))),
      cfg.measurements.groups.map((g) => h("tbody",
        h("tr.group", h("th", { colSpan: 4 }, g.label)),
        g.fields.map((fl) => h("tr",
          h("td", fl.label, fl.unit ? h("small", ` (${fl.unit})`) : ""),
          h("td", input("measurements_before", fl)),
          h("td", input("measurements_after", fl)),
          h("td.delta", (deltas[fl.key] = h("span", fl.type === "text" ? "" : delta(fl.key)))))))));
  }
  const measureBox = h("div.table-scroll", measurementTable());
  const copyBefore = async () => {
    const hasAfter = Object.values(state.measurements_after || {}).some((v) => v);
    if (hasAfter && !(await confirmDialog("Vorhandene Nachher-Werte überschreiben?", "Überschreiben"))) return;
    set("measurements_after", { ...state.measurements_before });
    clear(measureBox, measurementTable());
  };

  // ------------------------------------------------------------ Videos
  const grid = h("div.video-grid");
  const compareBtn = h("button.btn.primary", { onclick: () => compare([...selected]) }, "Vergleichen");
  const labelIn = h("input", { placeholder: "Bezeichnung, z. B. „Sattel +5 mm“" });
  const notesIn = h("input", { placeholder: "Was wurde geändert? (optional)" });
  const progress = h("div.upload-progress", { hidden: true }, h("div.bar"), h("span"));

  const fileInput = (capture) => {
    const inp = h("input", { type: "file", accept: "video/*", hidden: true, onchange: () => upload(inp) });
    if (capture) inp.setAttribute("capture", "environment");
    return inp;
  };
  const camInput = fileInput(true);
  const libInput = fileInput(false);

  async function upload(inp) {
    const file = inp.files[0];
    inp.value = "";
    if (!file) return;
    progress.hidden = false;
    const bar = progress.querySelector(".bar"), txt = progress.querySelector("span");
    try {
      await api.upload(id, file, { label: labelIn.value, notes: notesIn.value }, (p) => {
        bar.style.width = `${p * 100}%`;
        txt.textContent = `Hochladen … ${Math.round(p * 100)} %`;
      });
      labelIn.value = notesIn.value = "";
      toast("Video hochgeladen – Analyse läuft");
      await refreshVideos();
    } catch (e) {
      toast(`Upload fehlgeschlagen: ${e.message}`, "error");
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
        h("span.step", v.step === 0 ? "Start" : `#${v.step}`),
        v.status === "processing" || v.status === "queued"
          ? h("div.progress", h("div", { style: { width: `${(v.progress || 0) * 100}%` } })) : null),
      h("div.body",
        h("strong", v.label),
        v.notes ? h("small", v.notes) : null,
        h(`small.status.${v.status}`, statusText(v), v.status === "error" ? `: ${v.error}` : ""),
        h("div.row",
          h("label.check", check, " vergleichen"),
          v.status === "error" && h("button.btn.small", { onclick: () => reanalyze(v.id) }, "Erneut analysieren"))));
  }

  function renderVideos() {
    clear(grid, videos.length ? videos.map(videoCard)
      : h("div.empty", h("p", "Noch keine Videos. Nehmen Sie zuerst die Ausgangssituation auf.")));
    updateCompare();
    labelIn.placeholder = videos.length ? `Anpassung ${videos.length}, z. B. „Sattel +5 mm“` : "Ausgangssituation";
  }
  function updateCompare() {
    for (const vid of [...selected]) if (!videos.some((v) => v.id === vid && v.status === "done")) selected.delete(vid);
    compareBtn.disabled = selected.size < 2;
    compareBtn.textContent = selected.size >= 2 ? `${selected.size} Videos vergleichen` : "Vergleichen (2–4 wählen)";
  }
  function compare(ids) {
    if (ids.length > 4) return toast("Bitte höchstens 4 Videos auswählen", "error");
    location.hash = `#/compare/${ids.join(",")}`;
  }
  const compareFirstLast = () => {
    const done = videos.filter((v) => v.status === "done");
    if (done.length < 2) return toast("Mindestens zwei analysierte Videos nötig", "error");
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
    if (!(await confirmDialog("Dieses Fitting mit allen Videos löschen?"))) return;
    await api.del(`/api/fittings/${id}`);
    location.hash = `#/customers/${f.customer_id}`;
  }

  // ------------------------------------------------------------ Layout
  const c = f.customer;
  clear(app,
    h("nav.crumbs",
      h("a", { href: "#/" }, "Kunden"),
      h("a", { href: `#/customers/${c.id}` }, fmt.name(c)),
      h("span", `Fitting ${fmt.date(f.date)}`)),
    h("div.page-head",
      h("div", h("h1", fmt.name(c)), h("p.muted", `Fitting vom ${fmt.date(f.date)}`, " ", saveState)),
      h("a.btn.primary", { href: `#/report/${id}` }, "Abschlussbericht")),

    h("section.card",
      h("h2", h("span.sec-num", "1"), "Fahrrad & Ziele"),
      h("div.form-grid", formFields(BIKE_FIELDS, state, set))),

    h("section.card",
      h("div.card-head",
        h("h2", h("span.sec-num", "2"), "SMARTfit-Vermessung"),
        h("button.btn.small", { onclick: copyBefore }, "Vorher → Nachher übernehmen")),
      h("p.muted", "Vorher: Vermessung zu Beginn. Nachher: Vermessung nach dem Fitting. Δ wird automatisch berechnet."),
      measureBox),

    h("section.card",
      h("h2", h("span.sec-num", "3"), "Videos & Anpassungen"),
      h("div.recorder",
        h("div.form-grid.tight",
          h("label.field", h("span", "Bezeichnung"), labelIn),
          h("label.field", h("span", "Änderung"), notesIn)),
        h("div.actions",
          h("button.btn.primary.big", { onclick: () => camInput.click() }, "● Video aufnehmen"),
          h("button.btn.big", { onclick: () => libInput.click() }, "Video aus Mediathek"),
          camInput, libInput),
        h("p.hint", "Tipp: Kamera seitlich auf Höhe des Tretlagers, Rad komplett im Bild, 10–20 Sekunden bei gleichmäßiger Trittfrequenz, 60 fps."),
        progress),
      grid,
      h("div.actions",
        h("button.btn", { onclick: compareFirstLast }, "Ausgangssituation vs. letztes Video"),
        compareBtn)),

    h("section.card",
      h("h2", h("span.sec-num", "4"), "Ergebnis & Empfehlungen"),
      h("div.form-grid", formFields([
        { key: "recommendations", label: "Zusammenfassung & Empfehlungen für den Kunden (erscheint im Bericht)", type: "textarea", rows: 6, wide: true },
        { key: "notes", label: "Interne Notizen (nicht im Bericht)", type: "textarea", rows: 3, wide: true },
      ], state, set))),

    h("div.actions.page-foot",
      h("button.btn.danger.ghost", { onclick: removeFitting }, "Fitting löschen"),
      h("a.btn.primary.big", { href: `#/report/${id}` }, "Abschlussbericht öffnen")),
  );
  renderVideos();

  return () => { clearInterval(poll); save.flush(); };
}
