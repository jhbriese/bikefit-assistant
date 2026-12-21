// Consent form as a document: used by the customer's page and for printing.
import { t } from "./i18n.js";
import { fmt, h } from "./ui.js";

/** "Decision of … (on site, …)" */
export const statusLine = (c) => t("consent.status", {
  date: fmt.date(c.signed_on), method: t(`consent.method.${c.method}`), name: c.signed_by || c.recorded_by || "–",
});

/**
 * @param form    wording from the server {title, intro, items, info, policy_url}
 * @param opts    {name, choices: {key: bool} | null, onChange(key, value)}
 *                with onChange: checkboxes; otherwise "yes/no" boxes for printing (choices null = blank)
 * @returns elements
 */
export function consentDocument(form, { name, choices = null, onChange = null } = {}) {
  const box = (checked, label) => h("span.box", h("i", checked ? "☒" : "☐"), " ", label);
  const item = (i) => {
    const head = [h("strong", i.label), i.required && h("small.muted", ` (${t("consent.required")})`)];
    if (onChange) {
      return h("label.consent-item",
        h("input", { type: "checkbox", name: i.key, checked: !!choices?.[i.key], onchange: (e) => onChange(i.key, e.target.checked) }),
        h("span", h("span", head), h("span.text", i.text)));
    }
    return h("div.consent-item.print",
      h("span", h("span", head), h("span.text", i.text)),
      h("span.boxes", box(choices?.[i.key] === true, t("consent.yes")), box(choices && !choices[i.key], t("consent.no"))));
  };
  return [
    h("h1", form.title),
    name && h("p", h("strong", t("consent.greeting", { name }))),
    h("p", form.intro),
    h("div.consent-items", form.items.map(item)),
    h("div.consent-info",
      form.info.map((i) => h("p", h("strong", `${i.title}: `), i.text)),
      form.policy_url && h("p", h("strong", `${t("consent.policy")}: `),
        h("a", { href: form.policy_url, target: "_blank", rel: "noopener noreferrer" }, form.policy_url))),
  ];
}
