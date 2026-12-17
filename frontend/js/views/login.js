// Anmeldung bzw. Ersteinrichtung (erster Administrator).
import { api } from "../api.js";
import { session } from "../session.js";
import { clear, h } from "../ui.js";

export function loginView(app, setup, onSuccess) {
  const err = h("p.form-error", { hidden: true });
  const user = h("input", { name: "username", autocomplete: "username", autocapitalize: "none", autocorrect: "off", spellcheck: false, required: true });
  const name = h("input", { name: "display_name", autocomplete: "name" });
  const pw = h("input", { type: "password", name: "password", autocomplete: setup ? "new-password" : "current-password", required: true });
  const pw2 = h("input", { type: "password", autocomplete: "new-password" });
  const btn = h("button.btn.primary.big", { type: "submit" }, setup ? "Administrator anlegen" : "Anmelden");

  async function submit(e) {
    e.preventDefault();
    err.hidden = true;
    if (setup && pw.value !== pw2.value) return showErr("Die Passwörter stimmen nicht überein");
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
        shop.logo ? h("img", { src: shop.logo, alt: "" }) : null,
        h("div", h("h1", "Bike-Fitting"), shop.name ? h("p.muted", shop.name) : null)),
      setup && h("p.notice", "Willkommen! Legen Sie zuerst ein Administrator-Konto an. Damit können Sie anschließend weitere Benutzer anlegen."),
      h("label.field", h("span", "Benutzername"), user),
      setup && h("label.field", h("span", "Anzeigename (z. B. Vor- und Nachname)"), name),
      h("label.field", h("span", "Passwort"), pw),
      setup && h("label.field", h("span", "Passwort wiederholen"), pw2),
      setup && h("small.muted", "Mindestens 8 Zeichen."),
      err,
      btn)));
  user.focus();
}
