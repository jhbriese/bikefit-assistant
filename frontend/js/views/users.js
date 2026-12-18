// Benutzerverwaltung (nur Administratoren).
import { api } from "../api.js";
import { t } from "../i18n/index.js";
import { session } from "../session.js";
import { clear, confirmDialog, fmt, h, toast } from "../ui.js";

const roleLabel = (r) => t(`role.${r}`);

export async function usersView(app) {
  if (!session.isAdmin) {
    clear(app, h("div.empty", h("p", t("common.adminOnly"))));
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
      h("strong", u.display_name, u.id === session.user.id ? h("small.muted", ` (${t("users.you")})`) : ""),
      h("small", `${u.username} · ${roleLabel(u.role)}${u.active ? "" : ` · ${t("users.inactive")}`}`,
        u.last_login ? ` · ${t("users.lastLogin", { date: fmt.date(u.last_login) })}` : "")),
    h("button.btn.small", { onclick: () => edit(u) }, t("common.edit")));

  function edit(u) {
    const isNew = !u;
    u = u || { username: "", display_name: "", role: "fitter", active: 1 };
    const f = {
      username: h("input", { value: u.username, autocapitalize: "none", autocorrect: "off", autocomplete: "off" }),
      display_name: h("input", { value: u.display_name }),
      role: h("select", ["admin", "fitter"].map((k) => h("option", { value: k, selected: k === u.role }, roleLabel(k)))),
      active: h("input", { type: "checkbox", checked: !!u.active }),
      password: h("input", { type: "password", autocomplete: "new-password", placeholder: isNew ? t("login.min8") : t("users.pwUnchanged") }),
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
        toast(isNew ? t("users.created") : t("common.saved"));
        load();
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    }
    async function remove() {
      if (!(await confirmDialog(t("users.confirmDelete", { name: u.display_name })))) return;
      try {
        await api.del(`/api/users/${u.id}`);
        close();
        load();
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    }

    const dlg = h("div.modal-backdrop",
      h("form.modal.wide", { onsubmit: save },
        h("h2", isNew ? t("users.new") : t("users.edit")),
        h("div.form-grid",
          h("label.field", h("span", t("login.username")), f.username),
          h("label.field", h("span", t("users.displayName")), f.display_name),
          h("label.field", h("span", t("users.role")), f.role),
          h("label.field", h("span", isNew ? t("login.password") : t("users.newPassword")), f.password),
          !isNew && h("label.check.wide", f.active, ` ${t("users.activeHint")}`)),
        h("p.muted.small", t("users.roleHint")),
        err,
        h("div.actions",
          !isNew && u.id !== session.user.id && h("button.btn.danger.ghost", { type: "button", onclick: remove }, t("common.delete")),
          h("span.grow"),
          h("button.btn", { type: "button", onclick: close }, t("common.cancel")),
          h("button.btn.primary", { type: "submit" }, t("common.save")))));
    document.body.append(dlg);
    (isNew ? f.username : f.display_name).focus();
  }

  clear(app,
    h("div.page-head",
      h("h1", t("users.title")),
      h("button.btn.primary", { onclick: () => edit(null) }, t("users.add"))),
    list);
  await load();
}
