// Eigenes Konto: Sprache, App installieren, Passwort ändern.
import { api } from "../api.js";
import { LANGUAGES, getLang, setLang, t } from "../i18n/index.js";
import { install, installState, onInstallChange } from "../pwa.js";
import { session } from "../session.js";
import { clear, h, toast } from "../ui.js";

export function accountView(app) {
  const cur = h("input", { type: "password", autocomplete: "current-password", required: true });
  const nw = h("input", { type: "password", autocomplete: "new-password", required: true });
  const nw2 = h("input", { type: "password", autocomplete: "new-password", required: true });
  const err = h("p.form-error", { hidden: true });

  async function submit(e) {
    e.preventDefault();
    err.hidden = true;
    if (nw.value !== nw2.value) { err.textContent = t("account.mismatch"); err.hidden = false; return; }
    try {
      await api.post("/api/auth/password", { current: cur.value, new: nw.value });
      cur.value = nw.value = nw2.value = "";
      toast(t("account.pwChanged"));
    } catch (ex) { err.textContent = ex.message; err.hidden = false; }
  }

  // ------------------------------------------------------------ App installieren
  const installBox = h("div.card");
  function renderInstall() {
    const st = installState();
    clear(installBox,
      h("p.muted", t("install.intro")),
      st === "installed" && h("p", h("strong", t("install.installed"))),
      st === "prompt" && h("button.btn.primary", { type: "button", onclick: async () => {
        if (await install()) toast(t("install.done"));
        renderInstall();
      } }, t("install.button")),
      st === "ios" && h("ol.install-steps",
        h("li", t("install.ios1")), h("li", t("install.ios2")), h("li", t("install.ios3"))),
      st === "insecure" && h("p.notice", t("install.insecure")),
      st === "manual" && h("p", t("install.manual")));
  }
  renderInstall();
  const off = onInstallChange(renderInstall);

  const u = session.user;
  clear(app,
    h("div.page-head", h("h1", t("account.title"))),
    h("section.card",
      h("p", h("strong", u.display_name), h("span.muted", ` · ${u.username} · ${t(`role.${u.role}`)}`))),
    h("section",
      h("h2", t("account.language")),
      h("div.card",
        h("p.muted", t("account.languageHint")),
        h("div.segmented", Object.entries(LANGUAGES).map(([code, label]) =>
          h("button", { class: code === getLang() ? "active" : "", onclick: () => setLang(code) }, label))))),
    h("section", h("h2", t("install.title")), installBox),
    h("section",
      h("h2", t("account.changePw")),
      h("form.card.form-grid", { onsubmit: submit },
        h("label.field", h("span", t("account.currentPw")), cur),
        h("label.field", h("span", t("account.newPw")), nw),
        h("label.field", h("span", t("account.newPwRepeat")), nw2),
        err,
        h("div.actions.wide", h("button.btn.primary", { type: "submit" }, t("account.changePw"))))));
  return off;
}
