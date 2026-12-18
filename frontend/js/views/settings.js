// Einstellungen (nur Administratoren).
//   Allgemein: Shop-Daten, Standardsprache, Logo, CSS für Theme und Bericht
//   Fitting:   Analyse-Modell, SMARTfit-Felder, Kennwerte & Zielbereiche
//   Displays:  Display-PCs anlegen (API-Key), Schlüssel erneuern, löschen
import { api } from "../api.js";
import { LANGUAGES, locale, t, tl } from "../i18n/index.js";
import { resetThemeColors } from "../overlay.js";
import { session } from "../session.js";
import { applyShop, fitLogo, isDefaultLogo, logoSrc, reloadStylesheet } from "../shell.js";
import { clear, confirmDialog, fmt, h, parseNum, toast } from "../ui.js";

const LANG_CODES = Object.keys(LANGUAGES);

export async function settingsView(app, tab = "general") {
  if (!session.isAdmin) {
    clear(app, h("div.empty", h("p", t("common.adminOnly"))));
    return;
  }
  const s = await api.get("/api/admin/settings");
  const tabs = h("div.segmented.tabs",
    h("a", { href: "#/settings/general", class: tab === "general" ? "active" : "" }, t("settings.general")),
    h("a", { href: "#/settings/fitting", class: tab === "fitting" ? "active" : "" }, t("settings.fitting")),
    h("a", { href: "#/settings/displays", class: tab === "displays" ? "active" : "" }, t("settings.displays")));
  const body = h("div");
  clear(app, h("div.page-head", h("h1", t("nav.settings")), tabs), body);
  if (tab === "fitting") return fittingTab(body, s);
  if (tab === "displays") return displaysTab(body);
  return generalTab(body, s);
}

const changed = () => api.config.invalidate();

/** Eingaben für einen mehrsprachigen Text ({de, en}). */
function langInputs(obj, onChange, { placeholder = "" } = {}) {
  return LANG_CODES.map((code) => h("label.lang-input",
    h("span.lang-tag", code.toUpperCase()),
    h("input", {
      value: obj?.[code] ?? (code === "de" && typeof obj === "string" ? obj : ""),
      placeholder,
      oninput: (e) => onChange(code, e.target.value),
    })));
}

// ============================================================ Allgemein

function generalTab(root, s) {
  // ------------------------------------------------------------ Shop
  const shop = { ...s.shop };
  let language = s.language;
  const shopField = (key, label, wide) => h(`label.field${wide ? ".wide" : ""}`, h("span", label),
    h("input", { value: shop[key] || "", oninput: (e) => (shop[key] = e.target.value) }));
  const langSel = h("select", { onchange: (e) => (language = e.target.value) },
    Object.entries(LANGUAGES).map(([c, l]) => h("option", { value: c, selected: c === language }, l)));

  async function saveShop(e) {
    e.preventDefault();
    try {
      const res = await api.put("/api/admin/settings/general", { shop, language });
      applyShop(res.shop);
      changed();
      toast(t("common.saved"));
    } catch (ex) { toast(ex.message, "error"); }
  }

  // ------------------------------------------------------------ Logo
  // Vorschau auf hellem (Bericht, Anmeldung) und dunklem Grund (Kopfzeile)
  const prevLight = fitLogo(h("img", { alt: "" }), "light");
  const prevDark = fitLogo(h("img", { alt: "" }), "dark");
  const showLogo = (shop) => {
    const def = isDefaultLogo(shop);
    prevLight.classList.toggle("wordmark", def);
    prevDark.classList.toggle("wordmark", def);
    prevLight.src = logoSrc(shop, "light");
    prevDark.src = logoSrc(shop, "dark");
  };
  showLogo(s.shop);
  const preview = h("div.logo-previews",
    h("div.logo-preview", prevLight),
    h("div.logo-preview.dark", prevDark));
  const fileIn = h("input", { type: "file", accept: ".png,.jpg,.jpeg,.webp,.svg,image/png,image/jpeg,image/webp,image/svg+xml", hidden: true,
    onchange: async () => {
      const file = fileIn.files[0];
      fileIn.value = "";
      if (!file) return;
      try {
        const res = await api.uploadFile("/api/admin/logo", file);
        showLogo(res.shop);
        applyShop(res.shop);
        changed();
        toast(t("settings.logoSaved"));
      } catch (ex) { toast(ex.message, "error"); }
    } });
  async function resetLogo() {
    const res = await api.del("/api/admin/logo");
    showLogo(res.shop);
    applyShop(res.shop);
    changed();
    toast(t("settings.logoReset"));
  }

  clear(root,
    h("form.card", { onsubmit: saveShop },
      h("h2", t("settings.shop")),
      h("p.muted", t("settings.shopHint")),
      h("div.form-grid",
        shopField("name", t("settings.shopName")),
        shopField("address", t("settings.address"), true),
        shopField("phone", t("customer.phone")),
        shopField("email", t("customer.email")),
        shopField("website", t("settings.website")),
        h("label.field", h("span", t("settings.defaultLang")), langSel)),
      h("p.muted.small", t("settings.defaultLangHint")),
      h("div.actions", h("button.btn.primary", { type: "submit" }, t("common.save")))),

    h("section.card",
      h("h2", t("settings.logo")),
      h("div.logo-row",
        preview,
        h("div",
          h("p.muted", t("settings.logoHint")),
          h("div.actions",
            h("button.btn.primary", { type: "button", onclick: () => fileIn.click() }, t("settings.logoUpload")),
            h("button.btn", { type: "button", onclick: resetLogo }, t("settings.logoDefault")),
            fileIn)))),

    h("section.card",
      h("h2", t("settings.css")),
      h("p.muted", t("settings.cssHint")),
      cssEditor("theme.css", t("settings.cssTheme"), s.css["theme.css"]),
      cssEditor("report.css", t("settings.cssReport"), s.css["report.css"])),
  );
}

function cssEditor(name, title, isCustom) {
  const badge = h("span.badge", isCustom ? t("settings.cssCustom") : t("settings.cssDefault"));
  const area = h("textarea.code", { rows: 18, spellcheck: false, placeholder: t("common.loading") });
  const box = h("details.css-editor",
    h("summary", h("strong", title), " ", h("code", name), " ", badge),
    area,
    h("div.actions",
      h("button.btn", { type: "button", onclick: reset }, t("settings.cssReset")),
      h("span.grow"),
      h("button.btn.primary", { type: "button", onclick: save }, t("common.save"))));
  let loaded = false;
  box.addEventListener("toggle", async () => {
    if (!box.open || loaded) return;
    const res = await api.get(`/api/admin/css/${name}`);
    area.value = res.content;
    loaded = true;
  });
  const apply = (res) => {
    badge.textContent = res.custom ? t("settings.cssCustom") : t("settings.cssDefault");
    area.value = res.content;
    reloadStylesheet(name);
    setTimeout(resetThemeColors, 300);
  };
  async function save() {
    try {
      apply(await api.put(`/api/admin/css/${name}`, { content: area.value }));
      toast(t("settings.cssSaved"));
    } catch (ex) { toast(ex.message, "error"); }
  }
  async function reset() {
    if (!(await confirmDialog(t("settings.cssConfirmReset", { name }), t("settings.cssReset")))) return;
    apply(await api.del(`/api/admin/css/${name}`));
    toast(t("settings.cssWasReset"));
  }
  return box;
}

// ============================================================ Fitting

function fittingTab(root, s) {
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const state = {
    pose_model: s.pose_model,
    groups: clone(s.measurements.groups),
    metrics: clone(s.metrics.metrics),
    profiles: clone(s.metrics.profiles || []),
  };
  let profileIdx = 0;
  const dirtyInfo = h("span.muted.small", "");
  const dirty = () => { dirtyInfo.textContent = t("settings.unsaved"); };
  const move = (arr, i, d) => {
    const j = i + d;
    if (j < 0 || j >= arr.length) return;
    [arr[i], arr[j]] = [arr[j], arr[i]];
  };
  const setText = (obj, prop) => (code, v) => {
    if (typeof obj[prop] !== "object" || obj[prop] == null) obj[prop] = obj[prop] ? { de: obj[prop] } : {};
    obj[prop][code] = v;
    dirty();
  };
  const iconBtn = (label, title, fn) => h("button.btn.icon.small", { type: "button", title, onclick: () => { fn(); dirty(); renderAll(); } }, label);

  // ------------------------------------------------------------ Analyse
  const models = ["lite", "full", "heavy"];
  const modelBox = h("div.choice-list", models.map((m) => h("label.choice",
    h("input", { type: "radio", name: "pose_model", value: m, checked: m === state.pose_model,
      onchange: () => { state.pose_model = m; dirty(); } }),
    h("span", h("strong", t(`settings.model.${m}`)), h("small", t(`settings.model.${m}.hint`))))));

  // ------------------------------------------------------------ SMARTfit
  const measureBox = h("div");
  function renderMeasurements() {
    clear(measureBox,
      state.groups.map((g, gi) => h("div.editor-group",
        h("div.editor-group-head",
          h("div.lang-inputs", langInputs(g.label, setText(g, "label"), { placeholder: t("settings.groupName") })),
          iconBtn("↑", t("settings.up"), () => move(state.groups, gi, -1)),
          iconBtn("↓", t("settings.down"), () => move(state.groups, gi, 1)),
          h("button.btn.icon.small.danger.ghost", { type: "button", title: t("settings.removeGroup"), onclick: async () => {
            if (g.fields.length && !(await confirmDialog(t("settings.confirmRemoveGroup", { name: tl(g.label) }), t("common.delete")))) return;
            state.groups.splice(gi, 1); dirty(); renderAll();
          } }, "✕")),
        h("div.table-scroll", h("table.editor",
          h("thead", h("tr", h("th", t("settings.label")), h("th", t("settings.unit")), h("th", t("settings.type")), h("th"))),
          h("tbody", g.fields.map((f, fi) => h("tr",
            h("td.lang-inputs", { title: f.key ? t("settings.key", { key: f.key }) : t("settings.newField") },
              langInputs(f.label, setText(f, "label"))),
            h("td", h("input.unit", { value: f.unit || "", oninput: (e) => { f.unit = e.target.value; dirty(); } })),
            h("td", h("select", { onchange: (e) => { f.type = e.target.value; dirty(); } },
              h("option", { value: "number", selected: f.type !== "text" }, t("settings.typeNumber")),
              h("option", { value: "text", selected: f.type === "text" }, t("settings.typeText")))),
            h("td.row-actions",
              iconBtn("↑", t("settings.up"), () => move(g.fields, fi, -1)),
              iconBtn("↓", t("settings.down"), () => move(g.fields, fi, 1)),
              iconBtn("✕", t("settings.removeField"), () => g.fields.splice(fi, 1)))))))),
        h("button.btn.small", { type: "button", onclick: () => { g.fields.push({ label: {}, unit: "mm" }); dirty(); renderAll(); } },
          t("settings.addField")))),
      h("button.btn", { type: "button", onclick: () => { state.groups.push({ label: {}, fields: [] }); dirty(); renderAll(); } },
        t("settings.addGroup")));
  }

  // ------------------------------------------------------------ Kennwerte & Zielbereiche je Radtyp
  const metricsBox = h("div");
  function renderMetrics() {
    profileIdx = Math.min(profileIdx, state.profiles.length - 1);
    const prof = state.profiles[profileIdx];
    const targetIn = (m, i) => {
      const tg = prof.targets[m.key];
      return h("input.num-in", {
        inputmode: "decimal", value: tg && tg[i] != null ? fmt.input(tg[i]) : "",
        oninput: (e) => {
          const v = parseNum(e.target.value);
          const cur = prof.targets[m.key] ? [...prof.targets[m.key]] : [null, null];
          cur[i] = v;
          if (cur[0] == null && cur[1] == null) delete prof.targets[m.key];
          else prof.targets[m.key] = cur;
          dirty();
        },
      });
    };
    const select = (i) => { profileIdx = i; renderMetrics(); };
    const tabBtns = state.profiles.map((p, i) => h("button.btn.small", { type: "button", class: i === profileIdx ? "active" : "", onclick: () => select(i) },
      tl(p.label) || t("settings.profileNew")));
    const tabs = h("div.profile-tabs",
      tabBtns,
      h("button.btn.small.ghost", { type: "button", onclick: () => {
        // neuer Radtyp startet mit den Zielbereichen des gerade gewählten
        state.profiles.push({ label: {}, notes: {}, targets: clone(prof.targets) });
        profileIdx = state.profiles.length - 1;
        dirty(); renderMetrics();
      } }, t("settings.profileAdd")));

    const removeProfile = async () => {
      if (state.profiles.length < 2) return toast(t("settings.profileLast"), "error");
      if (!(await confirmDialog(t("settings.profileConfirmDelete", { name: tl(prof.label) }), t("common.delete")))) return;
      state.profiles.splice(profileIdx, 1);
      profileIdx = Math.max(0, profileIdx - 1);
      dirty(); renderMetrics();
    };
    const moveProfile = (d) => {
      const j = profileIdx + d;
      if (j < 0 || j >= state.profiles.length) return;
      move(state.profiles, profileIdx, d);
      profileIdx = j;
      dirty(); renderMetrics();
    };

    clear(metricsBox,
      tabs,
      h("div.editor-group.profile-editor",
        h("div.editor-group-head",
          h("div.lang-inputs", langInputs(prof.label, (code, v) => {
            setText(prof, "label")(code, v);
            tabBtns[profileIdx].textContent = tl(prof.label) || t("settings.profileNew");
          }, { placeholder: t("settings.profileName") })),
          h("button.btn.icon.small", { type: "button", title: t("settings.profileLeft"), onclick: () => moveProfile(-1) }, "←"),
          h("button.btn.icon.small", { type: "button", title: t("settings.profileRight"), onclick: () => moveProfile(1) }, "→"),
          h("button.btn.icon.small.danger.ghost", { type: "button", title: t("settings.profileDelete"), onclick: removeProfile }, "✕")),
        h("p.muted.small", profileIdx === 0 ? t("settings.profileDefault") : t("settings.profileHint")),
        h("div.table-scroll", h("table.editor.metrics-editor",
          h("thead", h("tr",
            h("th", t("settings.show")), h("th", t("settings.label")), h("th", t("settings.help")),
            h("th", t("settings.targetMin")), h("th", t("settings.targetMax")), h("th"))),
          h("tbody", state.metrics.map((m, i) => h(`tr${m.hidden ? ".is-hidden" : ""}`,
            h("td", h("input", { type: "checkbox", checked: !m.hidden, onchange: (e) => { m.hidden = !e.target.checked; dirty(); renderAll(); } })),
            h("td.lang-inputs", langInputs(m.label, setText(m, "label"))),
            h("td.lang-inputs", langInputs(m.help, setText(m, "help"))),
            h("td", m.key === "cadence" ? h("span.muted", "–") : targetIn(m, 0)),
            h("td", m.key === "cadence" ? h("span.muted", "–") : targetIn(m, 1)),
            h("td.row-actions",
              iconBtn("↑", t("settings.up"), () => move(state.metrics, i, -1)),
              iconBtn("↓", t("settings.down"), () => move(state.metrics, i, 1)))))))),
        h("label.field.profile-notes",
          h("span", t("settings.profileNotes")),
          h("div.lang-inputs", langTextareas(prof.notes, setText(prof, "notes"))))));
  }

  /** Mehrzeiliges Bemerkungsfeld je Sprache. */
  function langTextareas(obj, onChange) {
    return LANG_CODES.map((code) => h("div.lang-input",
      h("span.lang-tag", code.toUpperCase()),
      h("textarea", { rows: 6, value: (typeof obj === "string" ? (code === "de" ? obj : "") : obj?.[code]) || "",
        oninput: (e) => onChange(code, e.target.value) })));
  }

  function renderAll() { renderMeasurements(); renderMetrics(); }

  async function save() {
    for (const [pi, p] of state.profiles.entries()) {
      if (!tl(p.label)) { profileIdx = pi; renderMetrics(); return toast(t("settings.profileNoName"), "error"); }
      for (const m of state.metrics) {
        const tg = p.targets[m.key];
        if (tg && (tg[0] == null || tg[1] == null)) {
          profileIdx = pi; renderMetrics();
          return toast(t("settings.targetIncomplete", { name: `${tl(p.label)}: ${tl(m.label)}` }), "error");
        }
      }
    }
    try {
      const res = await api.put("/api/admin/settings/fitting", {
        pose_model: state.pose_model,
        measurements: state.groups,
        metrics: state.metrics.map(({ key, label, help, hidden }) => ({ key, label, help, hidden: !!hidden })),
        profiles: state.profiles,
      });
      state.groups = clone(res.measurements.groups);
      state.metrics = clone(res.metrics.metrics);
      state.profiles = clone(res.metrics.profiles);
      renderAll();
      changed();
      dirtyInfo.textContent = "";
      toast(t("common.saved"));
    } catch (ex) { toast(ex.message, "error"); }
  }
  async function resetDefaults() {
    if (!(await confirmDialog(t("settings.confirmResetFitting"), t("settings.resetDefaults")))) return;
    const res = await api.post("/api/admin/settings/fitting/reset");
    state.groups = clone(res.measurements.groups);
    state.metrics = clone(res.metrics.metrics);
    state.profiles = clone(res.metrics.profiles);
    renderAll();
    changed();
    dirtyInfo.textContent = "";
    toast(t("settings.wasReset"));
  }

  clear(root,
    h("section.card",
      h("h2", t("settings.analysis")),
      h("p.muted", t("settings.analysisHint")),
      modelBox),
    h("section.card",
      h("h2", t("settings.measureFields")),
      h("p.muted", t("settings.measureHint")),
      measureBox),
    h("section.card",
      h("h2", t("settings.metrics")),
      h("p.muted", t("settings.metricsHint")),
      metricsBox),
    h("div.sticky-save",
      h("button.btn.danger.ghost", { type: "button", onclick: resetDefaults }, t("settings.resetDefaults")),
      h("span.grow"),
      dirtyInfo,
      h("button.btn.primary", { type: "button", onclick: save }, t("settings.saveChanges"))),
  );
  renderAll();
}

// ============================================================ Displays

async function displaysTab(root) {
  const list = h("div");
  const keyBox = h("div");
  const nameIn = h("input", { placeholder: t("displays.namePlaceholder"), required: true, maxlength: 80 });

  const linkFor = (key) => `${location.origin}/display.html#key=${encodeURIComponent(key)}`;

  function showKey(display, key) {
    const link = linkFor(key);
    clear(keyBox, h("section.card.key-box",
      h("h3", t("displays.keyTitle", { name: display.name })),
      h("p.muted", t("displays.keyHint")),
      h("span.small", t("displays.link")),
      h("code", link),
      h("span.small", t("displays.key")),
      h("code", key),
      h("div.actions",
        h("button.btn.primary", { type: "button", onclick: () => copy(link) }, t("displays.copyLink")),
        h("button.btn", { type: "button", onclick: () => copy(key) }, t("displays.copyKey")),
        h("button.btn.ghost", { type: "button", onclick: () => clear(keyBox) }, t("displays.hideKey")))));
    keyBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      toast(t("displays.copied"));
    } catch {
      window.prompt(t("displays.copyManual"), text);   // z. B. ohne HTTPS kein Zugriff auf die Zwischenablage
    }
  }

  async function load() {
    const rows = await api.get("/api/admin/displays");
    clear(list, rows.length
      ? h("div.table-scroll", h("table.editor",
          h("thead", h("tr", h("th", t("displays.name")), h("th", t("displays.status")), h("th", t("displays.lastSeen")), h("th", t("displays.keyCol")), h("th"))),
          h("tbody", rows.map((d) => {
            const name = h("input", { value: d.name, maxlength: 80, onchange: () => rename(d, name.value) });
            return h("tr.display-row",
              h("td", name),
              h("td", h(`i.status-dot.${d.online ? "on" : "off"}`), " ", d.online ? t("cast.online") : t("cast.offlineShort")),
              h("td", d.last_seen ? new Date(d.last_seen).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" }) : "–"),
              h("td", h("code", d.key_hint)),
              h("td.actions",
                h("button.btn.small", { type: "button", onclick: () => newKey(d) }, t("displays.newKey")),
                h("button.btn.small.danger.ghost", { type: "button", onclick: () => remove(d) }, t("common.delete"))));
          }))))
      : h("p.muted", t("displays.empty")));
  }

  async function create(e) {
    e.preventDefault();
    try {
      const res = await api.post("/api/admin/displays", { name: nameIn.value.trim() });
      nameIn.value = "";
      await load();
      showKey(res.display, res.key);
    } catch (ex) { toast(ex.message, "error"); }
  }
  async function rename(d, name) {
    if (!name.trim()) return;
    try { await api.put(`/api/admin/displays/${d.id}`, { name: name.trim() }); toast(t("common.saved")); }
    catch (ex) { toast(ex.message, "error"); }
  }
  async function newKey(d) {
    if (!(await confirmDialog(t("displays.confirmNewKey", { name: d.name }), t("displays.newKey")))) return;
    const res = await api.post(`/api/admin/displays/${d.id}/key`);
    await load();
    showKey(res.display, res.key);
  }
  async function remove(d) {
    if (!(await confirmDialog(t("displays.confirmDelete", { name: d.name })))) return;
    await api.del(`/api/admin/displays/${d.id}`);
    clear(keyBox);
    load();
  }

  clear(root,
    h("section.card",
      h("h2", t("settings.displays")),
      h("p.muted", t("displays.intro")),
      h("ol.install-steps",
        h("li", t("displays.step1")),
        h("li", t("displays.step2")),
        h("li", t("displays.step3"))),
      list,
      h("form.row.wrap", { onsubmit: create, style: { marginTop: "1rem" } },
        h("label.field.grow", h("span", t("displays.newName")), nameIn),
        h("button.btn.primary", { type: "submit" }, t("displays.create")))),
    keyBox);
  await load();
}
