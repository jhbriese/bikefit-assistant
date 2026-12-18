// Anmeldung bzw. Ersteinrichtung (erster Administrator).
import { api } from "../api.js";
import { LANGUAGES, getLang, setLang, t } from "../i18n/index.js";
import { session } from "../session.js";
import { APP_NAME, fitLogo, isDefaultLogo, logoSrc } from "../shell.js";
import { clear, h } from "../ui.js";

export function loginView(app, setup, onSuccess) {
  const err = h("p.form-error", { hidden: true });
  const user = h("input", { name: "username", autocomplete: "username", autocapitalize: "none", autocorrect: "off", spellcheck: false, required: true });
  const name = h("input", { name: "display_name", autocomplete: "name" });
  const pw = h("input", { type: "password", name: "password", autocomplete: setup ? "new-password" : "current-password", required: true });
  const pw2 = h("input", { type: "password", autocomplete: "new-password" });
  const btn = h("button.btn.primary.big", { type: "submit" }, setup ? t("login.createAdmin") : t("login.submit"));

  async function submit(e) {
    e.preventDefault();
    err.hidden = true;
    if (setup && pw.value !== pw2.value) return showErr(t("account.mismatch"));
    btn.disabled = true;
    try {
      const u = setup
        ? await api.post("/api/auth/setup", { username: user.value, display_name: name.value, password: pw.value })
        : await api.post("/api/auth/login", { username: user.value, password: pw.value });
      onSuccess(u);
    } catch (ex) {
      showErr(ex.message);
      pw.value = "";
      pw.focus();
    } finally {
      btn.disabled = false;
    }
  }
  function showErr(m) { err.textContent = m; err.hidden = false; }

  const shop = session.shop || {};
  clear(app, h("div.login-wrap",
    h("form.card.login", { onsubmit: submit },
      h("div.login-brand",
        isDefaultLogo(shop)
          ? h("img.wordmark", { src: logoSrc(shop), alt: APP_NAME })
          : fitLogo(h("img", { src: logoSrc(shop), alt: "" }), "light"),
        h("div", isDefaultLogo(shop) ? null : h("h1", shop.name || APP_NAME),
          isDefaultLogo(shop) && shop.name ? h("p.muted", shop.name) : null)),
      setup && h("p.notice", t("login.setupHint")),
      h("label.field", h("span", t("login.username")), user),
      setup && h("label.field", h("span", t("login.displayName")), name),
      h("label.field", h("span", t("login.password")), pw),
      setup && h("label.field", h("span", t("login.passwordRepeat")), pw2),
      setup && h("small.muted", t("login.min8")),
      err,
      btn,
      h("div.lang-switch", Object.entries(LANGUAGES).map(([code, label]) =>
        h("button.linklike.small", { type: "button", class: code === getLang() ? "active" : "", onclick: () => setLang(code) }, label))))));
  user.focus();
}
