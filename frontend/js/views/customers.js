// Kundenliste mit Suche.
import { api } from "../api.js";
import { t } from "../i18n/index.js";
import { clear, debounce, fmt, h } from "../ui.js";

export async function customersView(app) {
  const list = h("div.list");
  const search = h("input.search", {
    type: "search", placeholder: t("customers.search"),
    oninput: debounce(() => load(), 250),
  });

  async function load() {
    const rows = await api.get(`/api/customers?q=${encodeURIComponent(search.value)}`);
    clear(list, rows.length ? rows.map(row) : h("div.empty", h("p", t("customers.none"))));
  }

  const row = (c) => h("a.list-item", { href: `#/customers/${c.id}` },
    h("div.avatar", (c.first_name[0] || "") + (c.last_name[0] || "")),
    h("div.grow",
      h("strong", fmt.name(c)),
      h("small", [c.email, c.phone].filter(Boolean).join(" · ") || "\u00a0")),
    h("div.meta",
      h("span.badge", t(c.fitting_count === 1 ? "customers.fittingOne" : "customers.fittingMany", { n: c.fitting_count })),
      c.last_fitting ? h("small", t("customers.last", { date: fmt.date(c.last_fitting) })) : null),
  );

  clear(app,
    h("div.page-head",
      h("h1", t("customers.title")),
      h("a.btn.primary", { href: "#/customers/new" }, t("customers.new"))),
    search,
    list);
  await load();
  search.focus();
}
