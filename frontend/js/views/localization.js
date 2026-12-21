// Settings → Localisation: default language, language packs and their texts.
import { api } from "../api.js";
import { getLang, loadTexts, setLanguages, t } from "../i18n.js";
import { clear, confirmDialog, debounce, h, toast } from "../ui.js";

// Sections of the text editor and the key prefixes they contain
const GROUPS = {
  general: ["common", "nav", "role", "status", "upload", "unit", "offline", "error"],
  account: ["login", "users", "account", "install"],
  customers: ["customers", "customer"],
  fitting: ["fitting", "bike", "measure"],
  privacy: ["privacy", "consent", "export"],
  videos: ["videos", "video", "view", "player", "angle", "metrics", "compare", "edit"],
  report: ["report"],
  displays: ["cast", "display", "displays"],
  settings: ["settings", "l10n"],
  config: ["config"],
};
const groupOf = (key) => {
  const prefix = key.split(".")[0];
  return Object.keys(GROUPS).find((g) => GROUPS[g].includes(prefix)) || "general";
};

/** Name of a language in the language itself, e.g. "fr" → "Français". */
function nativeName(code) {
  try {
    const name = new Intl.DisplayNames([code], { type: "language", fallback: "none" }).of(code) || "";
    return name.charAt(0).toLocaleUpperCase(code) + name.slice(1);
  } catch {
    return "";   // code not complete yet
  }
}

export async function localizationTab(root) {
  let data = await api.get("/api/admin/i18n");
  const listBox = h("div");
  const editorBox = h("div");
  let editor = null;       // {code, isDirty()}

  const fail = (ex) => toast(ex.message, "error");
  const mayDiscard = async () => !editor?.isDirty() || confirmDialog(t("l10n.confirmDiscard"), t("l10n.discard"));

  /** Show the new state; texts of the current language take effect immediately. */
  async function update(overview, code) {
    data = overview;
    setLanguages(data.languages);
    renderList();
    if (!code || code === getLang() || code === "en") {
      await loadTexts();
      api.config.invalidate();
      window.dispatchEvent(new Event("i18n:changed"));
    }
  }
  const reload = async (code) => update(await api.get("/api/admin/i18n"), code);

  // ------------------------------------------------------------ languages
  function renderList() {
    const defaultSel = h("select", { onchange: async () => {
      try {
        data = await api.put("/api/admin/i18n/default", { language: defaultSel.value });
        renderList();
        toast(t("common.saved"));
      } catch (ex) { fail(ex); }
    } }, data.languages.map((l) => h("option", { value: l.code, selected: l.code === data.default }, l.name)));

    clear(listBox,
      h("div.form-grid", h("label.field", h("span", t("settings.defaultLang")), defaultSel)),
      h("p.muted.small", t("settings.defaultLangHint")),
      h("div.table-scroll", h("table.editor.l10n-list",
        h("thead", h("tr", h("th", t("l10n.language")), h("th", t("l10n.code")), h("th", t("l10n.progress")), h("th", t("l10n.customized")), h("th"))),
        h("tbody", data.languages.map((l) => h("tr", { class: editor?.code === l.code ? "active" : "" },
          h("td", h("strong", l.name), l.code === data.default ? h("span.badge", t("l10n.default")) : null),
          h("td", h("code", l.code)),
          h("td", h("progress", { max: l.total, value: l.translated }), ` ${l.translated} / ${l.total}`),
          h("td", String(l.customized)),
          h("td.actions",
            h("button.btn.small", { type: "button", onclick: () => edit(l.code) }, t("common.edit")),
            h("a.btn.small", { href: `/api/admin/i18n/${l.code}/export`, download: `bikefit-${l.code}.po` }, t("l10n.export")),
            h("button.btn.small", { type: "button", onclick: () => importPack(l) }, t("l10n.import")),
            l.builtin
              ? h("button.btn.small.danger.ghost", { type: "button", disabled: !l.customized, onclick: () => remove(l) }, t("l10n.reset"))
              : h("button.btn.small.danger.ghost", { type: "button", disabled: l.code === data.default, onclick: () => remove(l) }, t("common.delete")))))))));
  }

  async function importPack(l) {
    if (!(await mayDiscard())) return;
    const input = h("input", { type: "file", accept: ".po,text/x-gettext-translation", onchange: async () => {
      const file = input.files[0];
      if (!file) return;
      try {
        const res = await api.uploadFile(`/api/admin/i18n/${l.code}/import`, file);
        await reload(l.code);
        toast(res.skipped ? t("l10n.importedSkipped", { n: res.imported, s: res.skipped }) : t("l10n.imported", { n: res.imported }));
        if (editor?.code === l.code) await openEditor(l.code);
      } catch (ex) { fail(ex); }
    } });
    input.click();
  }

  async function remove(l) {
    const question = l.builtin ? t("l10n.confirmReset", { name: l.name }) : t("l10n.confirmDelete", { name: l.name });
    if (!(await confirmDialog(question, l.builtin ? t("l10n.reset") : t("common.delete")))) return;
    try {
      const overview = await api.del(`/api/admin/i18n/${l.code}`);
      if (!l.builtin && l.code === getLang()) return location.reload();
      const wasOpen = editor?.code === l.code;
      if (wasOpen) closeEditor();
      await update(overview, l.code);
      if (wasOpen && l.builtin) await openEditor(l.code);
    } catch (ex) { fail(ex); }
  }

  // ------------------------------------------------------------ add a language
  const codeIn = h("input", { required: true, maxlength: 12, placeholder: t("l10n.codeHint"), autocapitalize: "none", spellcheck: false,
    oninput: () => {
      const code = codeIn.value.trim();
      if (!nameIn.dataset.edited) nameIn.value = code.length >= 2 ? nativeName(code) : "";
    } });
  const nameIn = h("input", { required: true, maxlength: 60, oninput: () => { nameIn.dataset.edited = nameIn.value ? "1" : ""; } });
  async function add(e) {
    e.preventDefault();
    if (!(await mayDiscard())) return;
    const code = codeIn.value.trim();
    try {
      await update(await api.post("/api/admin/i18n", { code, name: nameIn.value.trim() }), code);
      codeIn.value = nameIn.value = nameIn.dataset.edited = "";
      toast(t("l10n.added"));
      await openEditor(code);
    } catch (ex) { fail(ex); }
  }

  // ------------------------------------------------------------ texts
  async function edit(code) {
    if (await mayDiscard()) await openEditor(code).catch(fail);
  }
  function closeEditor() {
    editor = null;
    clear(editorBox);
  }

  async function openEditor(code) {
    let pack = await api.get(`/api/admin/i18n/${code}`);
    const changes = {};
    const meta = { name: pack.name, locale: pack.locale };
    let metaChanged = false;
    const isDirty = () => metaChanged || Object.keys(changes).length > 0;
    editor = { code, isDirty };
    renderList();

    const info = h("span.muted.small");
    const mark = () => { info.textContent = isDirty() ? t("settings.unsaved") : ""; };
    const rows = h("div");
    const search = h("input", { type: "search", placeholder: t("l10n.search"), "aria-label": t("l10n.search"), oninput: debounce(() => renderRows(), 250) });
    const filter = h("select", { "aria-label": t("l10n.filter"), onchange: () => renderRows() },
      ["all", "missing", "custom"].map((f) => h("option", { value: f }, t(`l10n.filter.${f}`))));

    const metaField = (key, label, placeholder) => h("label.field", h("span", label),
      h("input", { value: meta[key], placeholder, maxlength: 60, oninput: (e) => { meta[key] = e.target.value; metaChanged = true; mark(); } }));

    const textOf = (e) => changes[e.key] ?? e.text;

    function row(e) {
      const area = h("textarea", {
        rows: Math.min(8, 1 + Math.floor(Math.max(e.reference.length, e.text.length) / 70)), lang: code, maxlength: 5000,
        value: textOf(e), placeholder: e.original || e.reference, "aria-label": e.key,
        oninput: () => {
          if (area.value === e.text) delete changes[e.key];
          else changes[e.key] = area.value;
          el.classList.toggle("changed", e.key in changes);
          mark();
        },
      });
      const el = h("div.l10n-row", { class: e.key in changes ? "changed" : "" },
        h("div.l10n-ref", h("code", e.key), e.customized ? h("span.badge", t("l10n.customized")) : null, h("p", e.reference)),
        area);
      return el;
    }

    function renderRows() {
      const q = search.value.trim().toLowerCase();
      const found = pack.entries.filter((e) =>
        (filter.value === "all" || (filter.value === "missing" ? !textOf(e).trim() : e.customized || e.key in changes))
        && (!q || `${e.key}\n${e.reference}\n${textOf(e)}`.toLowerCase().includes(q)));
      const narrowed = q || filter.value !== "all";
      clear(rows, found.length ? Object.keys(GROUPS).map((g) => {
        const list = found.filter((e) => groupOf(e.key) === g);
        if (!list.length) return null;
        const missing = list.filter((e) => !textOf(e).trim()).length;
        const body = h("div");
        const box = h("details.css-editor", { open: !!narrowed },
          h("summary", h("strong", t(`l10n.group.${g}`)), h("span.badge", missing ? `${list.length - missing} / ${list.length}` : list.length)),
          body);
        const fill = () => { if (box.open && !body.firstChild) clear(body, list.map(row)); };
        box.addEventListener("toggle", fill);
        fill();
        return box;
      }) : h("p.muted", t("l10n.none")));
    }

    async function save() {
      try {
        pack = await api.put(`/api/admin/i18n/${code}`, { ...meta, texts: changes });
        for (const k of Object.keys(changes)) delete changes[k];
        metaChanged = false;
        await reload(code);
        mark();
        renderRows();
        toast(t("common.saved"));
      } catch (ex) { fail(ex); }
    }

    clear(editorBox,
      h("section.card",
        h("h2", t("l10n.editTitle", { name: pack.name })),
        h("p.muted", t("l10n.editHint")),
        h("div.form-grid",
          metaField("name", t("l10n.name")),
          metaField("locale", t("l10n.locale"), t("l10n.localeHint"))),
        h("div.l10n-tools", search, filter),
        rows),
      h("div.sticky-save",
        h("span.grow"), info,
        h("button.btn.primary", { type: "button", onclick: save }, t("settings.saveChanges"))));
    renderRows();
    editorBox.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  clear(root,
    h("section.card",
      h("h2", t("l10n.languages")),
      h("p.muted", t("l10n.languagesHint")),
      listBox,
      h("h3", t("l10n.add")),
      h("p.muted.small", t("l10n.addHint")),
      h("form.row.wrap.l10n-add", { onsubmit: add },
        h("label.field", h("span", t("l10n.code")), codeIn),
        h("label.field.grow", h("span", t("l10n.name")), nameIn),
        h("button.btn.primary", { type: "submit" }, t("l10n.add")))),
    editorBox);
  renderList();
}
