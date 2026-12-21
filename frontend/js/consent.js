// Consent page for customers, opened with a personal link: consent.html#lang=de&t=…
// The token is in the fragment, so it appears neither in server logs nor in referrers.
import { consentDocument } from "./consent-doc.js";
import { getLang, getLanguages, initLang, t } from "./i18n.js";
import { fitLogo, isDefaultLogo, logoSrc } from "./shell.js";
import { clear, confirmDialog, fmt, h } from "./ui.js";

const root = document.getElementById("consent");
const params = new URLSearchParams(location.hash.slice(1));
const token = params.get("t") || "";

async function request(method, body) {
  const res = await fetch("/api/consent", {
    method, cache: "no-store",
    headers: { "X-Lang": getLang(), "X-Consent-Token": token, ...(body && { "Content-Type": "application/json" }) },
    body: body && JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : t("common.errorCode", { code: res.status }));
  return data;
}

const message = (text) => clear(root, h("div.consent-page", languages(), h("p.notice", text)));

function languages() {
  return h("div.lang-switch", getLanguages().map(({ code, name }) =>
    h("button.linklike.small", { type: "button", class: code === getLang() ? "active" : "", onclick: () => {
      params.set("lang", code);
      history.replaceState(null, "", `#${params}`);
      start();
    } }, name)));
}

function show(data, saved = false) {
  const { form, shop, current } = data;
  document.title = form.title;
  // nothing is ticked in advance; only an earlier decision is shown again
  const choices = Object.fromEntries(form.items.map((i) => [i.key, !!current?.choices[i.key]]));
  const err = h("p.form-error", { hidden: true, role: "alert" });
  const signer = h("input", { value: current?.signed_by || "", maxlength: 200, autocomplete: "name" });
  const btn = h("button.btn.primary.big", { type: "submit" }, t("consent.submit"));

  async function save(values) {
    err.hidden = true;
    btn.disabled = true;
    try {
      const res = await request("POST", { choices: values, signed_by: signer.value, version: form.version });
      if (data.on_site) finished();
      else show(res, true);
      window.scrollTo(0, 0);
    } catch (e) {
      err.textContent = e.message;
      err.hidden = false;
      btn.disabled = false;
    }
  }
  async function withdraw() {
    if (await confirmDialog(t("consent.confirmWithdrawAll"), t("consent.withdrawAll"))) save({});
  }

  clear(root, h("form.consent-page", { onsubmit: (e) => { e.preventDefault(); save(choices); } },
    h("div.consent-head",
      fitLogo(h("img", { src: logoSrc(shop), alt: shop.name, class: isDefaultLogo(shop) ? "wordmark" : "" }), "light"),
      languages()),
    saved && h("div.notice.good", { role: "status" }, t("consent.thanks")),
    consentDocument(form, { name: data.name, choices, onChange: (k, v) => { choices[k] = v; } }),
    current && h("p.muted", t("consent.lastDecision", { date: fmt.date(current.signed_on) })),
    h("label.field", h("span", t("consent.signedBy")), signer),
    err,
    h("div.actions", btn,
      current && Object.values(current.choices).some(Boolean)
        && h("button.btn.danger.ghost", { type: "button", onclick: withdraw }, t("consent.withdrawAll")))));
}

/** Decision made on a device of the shop: leave nothing of the customer on the screen. */
function finished() {
  history.replaceState(null, "", location.pathname);
  clear(root, h("div.consent-page",
    h("div.notice.good", { role: "status" }, t("consent.thanksSite")),
    h("a.btn", { href: "/" }, t("common.toOverview"))));
}

async function start() {
  const status = await fetch("/api/auth/status").then((r) => r.json()).catch(() => null);
  await initLang(status, params.get("lang"));
  document.title = t("consent.title");
  if (!token) return message(t("consent.linkMissing"));
  try {
    show(await request("GET"));
  } catch (e) {
    message(e.message);
  }
}

window.addEventListener("hashchange", () => location.reload());   // another link opened in the same tab
start();
