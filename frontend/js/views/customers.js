// Kundenliste mit Suche.
import { api } from "../api.js";
import { clear, debounce, fmt, h } from "../ui.js";

export async function customersView(app) {
  const list = h("div.list");
  const search = h("input.search", {
    type: "search", placeholder: "Kunde suchen (Name, E-Mail, Telefon) …",
    oninput: debounce(() => load(), 250),
  });

  async function load() {
    const rows = await api.get(`/api/customers?q=${encodeURIComponent(search.value)}`);
    clear(list, rows.length ? rows.map(row) : h("div.empty", h("p", "Keine Kunden gefunden.")));
  }

  const row = (c) => h("a.list-item", { href: `#/customers/${c.id}` },
    h("div.avatar", (c.first_name[0] || "") + (c.last_name[0] || "")),
    h("div.grow",
      h("strong", fmt.name(c)),
      h("small", [c.email, c.phone].filter(Boolean).join(" · ") || " ")),
    h("div.meta",
      h("span.badge", `${c.fitting_count} Fitting${c.fitting_count === 1 ? "" : "s"}`),
      c.last_fitting ? h("small", `zuletzt ${fmt.date(c.last_fitting)}`) : null),
  );

  clear(app,
    h("div.page-head",
      h("h1", "Kunden"),
      h("a.btn.primary", { href: "#/customers/new" }, "+ Neuer Kunde")),
    search,
    list);
  await load();
  search.focus();
}
