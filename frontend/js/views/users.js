// Benutzerverwaltung (nur Administratoren).
import { api } from "../api.js";
import { session } from "../session.js";
import { clear, confirmDialog, fmt, h, toast } from "../ui.js";

const ROLE_LABEL = { admin: "Administrator", fitter: "Fitter" };

export async function usersView(app) {
  if (!session.isAdmin) {
    clear(app, h("div.empty", h("p", "Nur für Administratoren.")));
    return;
  }
  const list = h("div.list");

  async function load() {
    const users = await api.get("/api/users");
    clear(list, users.map(row));
  }

  const row = (u) => h(`div.list-item${u.active ? "" : ".inactive"}`,
    h("div.avatar", (u.display_name || u.username).split(/\s+/).map((w) => w[0]).join("").slice(0, 2)),
    h("div.grow",
      h("strong", u.display_name, u.id === session.user.id ? h("small.muted", " (Sie)") : ""),
      h("small", `${u.username} · ${ROLE_LABEL[u.role]}${u.active ? "" : " · deaktiviert"}`,
        u.last_login ? ` · zuletzt angemeldet ${fmt.date(u.last_login)}` : "")),
    h("button.btn.small", { onclick: () => edit(u) }, "Bearbeiten"));

  function edit(u) {
    const isNew = !u;
    u = u || { username: "", display_name: "", role: "fitter", active: 1 };
    const f = {
      username: h("input", { value: u.username, autocapitalize: "none", autocorrect: "off", autocomplete: "off" }),
      display_name: h("input", { value: u.display_name }),
      role: h("select", Object.entries(ROLE_LABEL).map(([k, l]) => h("option", { value: k, selected: k === u.role }, l))),
      active: h("input", { type: "checkbox", checked: !!u.active }),
      password: h("input", { type: "password", autocomplete: "new-password", placeholder: isNew ? "mind. 8 Zeichen" : "leer lassen = unverändert" }),
    };
    const err = h("p.form-error", { hidden: true });
    const close = () => dlg.remove();

    async function save(e) {
      e.preventDefault();
      const body = {
        username: f.username.value, display_name: f.display_name.value,
        role: f.role.value, active: f.active.checked,
      };
      if (f.password.value) body.password = f.password.value;
      try {
        if (isNew) await api.post("/api/users", body);
        else await api.put(`/api/users/${u.id}`, body);
        if (!isNew && u.id === session.user.id) Object.assign(session.user, { display_name: body.display_name, role: body.role });
        close();
        toast(isNew ? "Benutzer angelegt" : "Gespeichert");
        load();
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    }
    async function remove() {
      if (!(await confirmDialog(`Benutzer „${u.display_name}“ löschen?`))) return;
      try {
        await api.del(`/api/users/${u.id}`);
        close();
        load();
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    }

    const dlg = h("div.modal-backdrop",
      h("form.modal.wide", { onsubmit: save },
        h("h2", isNew ? "Neuer Benutzer" : "Benutzer bearbeiten"),
        h("div.form-grid",
          h("label.field", h("span", "Benutzername"), f.username),
          h("label.field", h("span", "Anzeigename"), f.display_name),
          h("label.field", h("span", "Rolle"), f.role),
          h("label.field", h("span", isNew ? "Passwort" : "Neues Passwort"), f.password),
          !isNew && h("label.check.wide", f.active, " Aktiv (darf sich anmelden)")),
        h("p.muted.small", "Administratoren dürfen zusätzlich Benutzer verwalten."),
        err,
        h("div.actions",
          !isNew && u.id !== session.user.id && h("button.btn.danger.ghost", { type: "button", onclick: remove }, "Löschen"),
          h("span.grow"),
          h("button.btn", { type: "button", onclick: close }, "Abbrechen"),
          h("button.btn.primary", { type: "submit" }, "Speichern"))));
    document.body.append(dlg);
    (isNew ? f.username : f.display_name).focus();
  }

  clear(app,
    h("div.page-head",
      h("h1", "Benutzer"),
      h("button.btn.primary", { onclick: () => edit(null) }, "+ Neuer Benutzer")),
    list);
  await load();
}
