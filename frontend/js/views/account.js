// Eigenes Konto: Passwort ändern.
import { api } from "../api.js";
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
    if (nw.value !== nw2.value) { err.textContent = "Die neuen Passwörter stimmen nicht überein"; err.hidden = false; return; }
    try {
      await api.post("/api/auth/password", { current: cur.value, new: nw.value });
      cur.value = nw.value = nw2.value = "";
      toast("Passwort geändert – andere Geräte wurden abgemeldet");
    } catch (ex) { err.textContent = ex.message; err.hidden = false; }
  }

  const u = session.user;
  clear(app,
    h("div.page-head", h("h1", "Mein Konto")),
    h("section.card",
      h("p", h("strong", u.display_name), h("span.muted", ` · ${u.username} · ${u.role === "admin" ? "Administrator" : "Fitter"}`))),
    h("section",
      h("h2", "Passwort ändern"),
      h("form.card.form-grid", { onsubmit: submit },
        h("label.field", h("span", "Aktuelles Passwort"), cur),
        h("label.field", h("span", "Neues Passwort (mind. 8 Zeichen)"), nw),
        h("label.field", h("span", "Neues Passwort wiederholen"), nw2),
        err,
        h("div.actions.wide", h("button.btn.primary", { type: "submit" }, "Passwort ändern")))));
}
