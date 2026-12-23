// Customer list with search.
import { api } from "../api.js";
import { t } from "../i18n.js";
import { clear, debounce, fmt, h } from "../ui.js";

export async function customersView(app) {
  const list = h("div.list");
  const search = h("input.search", {
    type: "search", placeholder: t("customers.search"),
    oninput: debounce(() => load(), 250),
  });

  const training = h("input", { type: "checkbox", onchange: () => load() });

  async function load() {
    let rows = await api.get(`/api/customers?q=${encodeURIComponent(search.value)}`);
    if (training.checked) rows = rows.filter((c) => c.consent?.training);
    clear(list, rows.length ? rows.map(row) : h("div.empty", h("p", t("customers.none"))));
  }

  const consentBadge = (c) => {
    if (!c.consent) return h("span.badge.warn", t("customers.noConsent"));
    if (!c.consent.base) return h("span.badge.alert", t("consent.withdrawn"));
    return c.consent.training ? h("span.badge.good", t("customers.training")) : null;
  };

  const row = (c) => h("a.list-item", { href: `#/customers/${c.id}` },
    h("div.avatar", (c.first_name[0] || "") + (c.last_name[0] || "")),
    h("div.grow",
      h("strong", fmt.name(c)),
      h("small", [c.email, c.phone].filter(Boolean).join(" · ") || "\u00a0")),
    consentBadge(c),
    h("div.meta",
      h("span.badge", t(c.fitting_count === 1 ? "customers.fittingOne" : "customers.fittingMany", { n: c.fitting_count })),
      c.last_fitting ? h("small", t("customers.last", { date: fmt.date(c.last_fitting) })) : null),
  );

  clear(app,
    h("div.page-head",
      h("h1", t("customers.title")),
      h("div.actions",
        h("a.btn", { href: "#/import" }, t("smartfit.import")),
        h("a.btn.primary", { href: "#/customers/new" }, t("customers.new")))),
    search,
    h("label.check.list-filter", training, t("customers.filterTraining")),
    list);
  await load();
  search.focus();
}
