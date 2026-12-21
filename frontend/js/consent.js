// Consent page for customers, opened with a personal link: consent.html#lang=de&t=…
// The token is in the fragment, so it appears neither in server logs nor in referrers.
import { consentDocument, statusLine } from "./consent-doc.js";
import { getLang, getLanguages, initLang, t } from "./i18n.js";
import { fitLogo, isDefaultLogo, logoSrc } from "./shell.js";
import { clear, confirmDialog, fmt, h } from "./ui.js";

const root = document.getElementById("consent");
const params = new URLSearchParams(location.hash.slice(1));
const token = params.get("t") || "";

async function send(method, path = "", body = null) {
  const res = await fetch(`/api/consent${path}`, {
    method, cache: "no-store",
    headers: { "X-Lang": getLang(), "X-Consent-Token": token, ...(body && { "Content-Type": "application/json" }) },
    body: body && JSON.stringify(body),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(typeof data.detail === "string" ? data.detail : t("common.errorCode", { code: res.status }));
  }
  return res;
}
const request = async (...args) => (await send(...args)).json();

/** Keep the recorded decision: print, save as PDF or have it sent by e-mail. */
function copyCard(data) {
  const info = h("p", { role: "status" });
  const run = (fn) => async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    info.className = "muted";
    info.textContent = "";
    try { await fn(btn); } catch (ex) { info.className = "form-error"; info.textContent = ex.message; }
    btn.disabled = false;
  };
  const save = run(async () => {
    const res = await send("GET", "/pdf");
    const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "consent.pdf";
    const url = URL.createObjectURL(await res.blob());
    const a = h("a", { href: url, download: name, hidden: true });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  });
  const mail = run(async (btn) => {
    await request("POST", "/mail");
    btn.hidden = true;
    info.textContent = t("consent.copyMailed");
  });
  return h("div.consent-copy",
    h("strong", t("consent.copyTitle")),
    h("div.actions",
      h("button.btn", { type: "button", onclick: () => window.print() }, t("consent.printForm")),
      h("button.btn", { type: "button", onclick: save }, t("consent.savePdf")),
      data.can_mail && h("button.btn", { type: "button", onclick: mail }, t("consent.copyToMe"))),
    info);
}

/** What is printed: the recorded decision instead of the form. */
const printSheet = (data) => h("article.consent-sheet.print-only",
  consentDocument(data.current.wording, { name: data.name, choices: data.current.choices }),
  h("p", h("strong", statusLine(data.current))));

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
      const res = await request("POST", "", { choices: values, signed_by: signer.value, version: form.version });
      if (data.on_site) finished(res.customer_id);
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

  clear(root, current && printSheet(data), h("form.consent-page", { onsubmit: (e) => { e.preventDefault(); save(choices); } },
    h("div.consent-head",
      fitLogo(h("img", { src: logoSrc(shop), alt: shop.name, class: isDefaultLogo(shop) ? "wordmark" : "" }), "light"),
      languages()),
    saved && h("div.notice.good", { role: "status" }, t("consent.thanks")),
    current && copyCard(data),
    consentDocument(form, { name: data.name, choices, onChange: (k, v) => { choices[k] = v; } }),
    current && h("p.muted", t("consent.lastDecision", { date: fmt.date(current.signed_on) })),
    h("label.field", h("span", t("consent.signedBy")), signer),
    err,
    h("div.actions", btn,
      current && Object.values(current.choices).some(Boolean)
        && h("button.btn.danger.ghost", { type: "button", onclick: withdraw }, t("consent.withdrawAll")))));
}

/** Decision made on a device of the shop: leave nothing of the customer on the screen. */
function finished(customerId) {
  history.replaceState(null, "", location.pathname);
  clear(root, h("div.consent-page",
    h("div.notice.good", { role: "status" }, t("consent.thanksSite")),
    h("a.btn", { href: `/#/customers/${customerId}` }, t("consent.toCustomer"))));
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
