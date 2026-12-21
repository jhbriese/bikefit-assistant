// Consent of a customer: card on the customer page and printed form.
import { api } from "../api.js";
import { consentDocument, statusLine } from "../consent-doc.js";
import { getLang, getLanguages, t } from "../i18n.js";
import { fitLogo, isDefaultLogo, logoSrc } from "../shell.js";
import { session } from "../session.js";
import { clear, confirmDialog, copyText, dialog, fmt, h, toast } from "../ui.js";

const PURPOSES = ["base", "smartfit", "video", "training"];
const badges = (choices) => h("div.consent-badges", PURPOSES.map((k) =>
  h(`span.badge.${choices[k] ? "good" : "alert"}`, `${choices[k] ? "✓" : "✕"} ${t(`consent.item.${k}`)}`)));

/** Card with status and actions. */
export async function consentCard(cid, customer) {
  const base = `/api/customers/${cid}`;
  const card = h("section.card");
  let state = await api.get(`${base}/consent`);
  const lang = h("select", { "aria-label": t("l10n.language") },
    getLanguages().map((l) => h("option", { value: l.code, selected: l.code === getLang() }, l.name)));

  /** Run an action, show errors and reload the card. */
  const act = (fn) => async () => {
    try {
      await fn();
      state = await api.get(`${base}/consent`);
      render();
    } catch (e) { toast(e.message, "error"); }
  };
  const link = (mode) => api.post(`${base}/consent/link`, { mode, lang: lang.value });

  const sendMail = act(async () => {
    const res = await link("mail");
    toast(t("consent.mailSent", { email: res.email }));
  });
  const mailPdf = act(async () => {
    const res = await api.post(`${base}/consent/mail`);
    toast(t("consent.copySent", { email: res.email }));
  });
  const openMail = act(async () => {
    const res = await link("manual");
    location.href = `mailto:${encodeURIComponent(res.email)}?subject=${encodeURIComponent(res.subject)}`
      + `&body=${encodeURIComponent(res.body.replace(/\n/g, "\r\n"))}`;
  });
  const copyLink = act(async () => copyText((await link("manual")).url));
  const showQr = act(async () => {
    const before = state.current?.id;
    const { qr } = await link("qr");
    if (await qrOverlay(qr, customer, async () => {
      const now = (await api.get(`${base}/consent`)).current;
      return !!now && now.id !== before;
    })) toast(t("consent.saved"));
  });
  const fillIn = async () => {
    try { location.href = (await link("on_site")).url; } catch (e) { toast(e.message, "error"); }
  };
  const record = act(async () => {
    const values = await recordDialog(state.current, customer);
    if (!values) return;
    await api.post(`${base}/consent`, { ...values, lang: lang.value });
    toast(t("consent.saved"));
    window.dispatchEvent(new Event("hashchange"));   // fields depend on the consent
  });
  const erase = (what) => act(async () => {
    if (!(await confirmDialog(t("consent.confirmErase")))) return;
    await api.del(`${base}/${what}`);
    window.dispatchEvent(new Event("hashchange"));   // rebuild the page: the form above shows measurements, too
  });

  function render() {
    const { current: c, link: sent, stored } = state;
    const open = sent && !sent.answered_at && (!c || c.created_at < sent.created_at);
    clear(card,
      h("div.card-head", h("h2", t("consent.heading")), h("div", lang)),
      c ? [h("p", statusLine(c)), badges(c.choices),
        h("div.actions",
          h("a.btn", { href: `#/consent/${cid}` }, t("consent.printForm")),
          h("a.btn", { href: `${base}/consent/pdf`, download: "" }, t("consent.savePdf")),
          state.mail && customer.email && h("button.btn", { type: "button", onclick: mailPdf }, t("consent.sendCopy"))),
        !state.mail && h("p.hint", t("consent.copySetup")),
        c.mailed_at && h("p.muted", t("consent.copyInfo", { email: c.mailed_to, date: fmt.date(c.mailed_at) })),
        h("h3.consent-new", t("consent.newDecision"))] : h("div.notice", t("consent.missing")),
      open && h("p.muted", sent.sent_to
        ? t("consent.linkSent", { email: sent.sent_to, date: fmt.date(sent.sent_at) })
        : t("consent.linkOpen", { date: fmt.date(sent.created_at) })),
      c && !c.choices.base && h("div.notice", t("consent.deleteCustomer")),
      c && !c.choices.video && stored.videos > 0 && h("div.notice.row",
        h("span.grow", t("consent.deleteVideos", { n: stored.videos })),
        h("button.btn.small.danger", { type: "button", onclick: erase("videos") }, t("consent.deleteVideosBtn"))),
      c && !c.choices.smartfit && (stored.measurements > 0 || stored.body) && h("div.notice.row",
        h("span.grow", t("consent.deleteMeasurements")),
        h("button.btn.small.danger", { type: "button", onclick: erase("measurements") }, t("consent.deleteMeasurementsBtn"))),
      !state.complete && h("div.notice", t("error.privacy_incomplete")),
      h("div.actions",
        state.public_url && state.mail && h("button.btn.primary", { type: "button", onclick: sendMail }, t("consent.sendMail")),
        state.public_url && !state.mail && h("button.btn.primary", { type: "button", onclick: openMail }, t("consent.openMail")),
        state.public_url && h("button.btn", { type: "button", onclick: copyLink }, t("consent.copyLink")),
        state.public_url && h("button.btn", { type: "button", onclick: showQr }, t("consent.showQr")),
        h("button.btn", { type: "button", onclick: fillIn }, t("consent.fillIn")),
        h("a.btn", { href: `#/consent/${cid}/blank` }, t("consent.blankForm")),
        h("button.btn", { type: "button", onclick: record }, t("consent.recordPaper"))),
      !state.public_url && h("p.hint", t("consent.setupHint")),
      state.history.length > 1 && h("details.consent-history",
        h("summary", `${t("consent.history")} (${state.history.length - 1})`),
        state.history.slice(1).map((x) => h("div", h("p", statusLine(x)), badges(x.choices)))));
  }
  render();
  return card;
}

/** QR code in full size for scanning with the customer's phone. Closes itself once the customer has decided. */
function qrOverlay(src, customer, answered) {
  return new Promise((resolve) => {
    let timer;
    const close = (done) => {
      clearTimeout(timer);
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("hashchange", onLeave);
      box.remove();
      resolve(done);
    };
    const onKey = (e) => { if (e.key === "Escape") close(false); };
    const onLeave = () => close(false);
    const check = async () => {
      const done = await answered().catch(() => false);   // e.g. short interruption of the Wi-Fi
      if (!box.isConnected) return;
      if (done) close(true);
      else timer = setTimeout(check, 3000);
    };
    const box = h("div.qr-overlay", { role: "dialog", "aria-modal": "true", "aria-label": t("consent.showQr") },
      h("h2", t("consent.qrTitle")),
      h("p", t("consent.greeting", { name: fmt.name(customer) })),
      h("img", { src, alt: t("consent.showQr") }),
      h("p.muted", t("consent.qrHint")),
      h("button.btn.big", { type: "button", onclick: () => close(false) }, t("consent.qrClose")));
    document.body.append(box);
    box.querySelector("button").focus();
    window.addEventListener("keydown", onKey);
    window.addEventListener("hashchange", onLeave);
    timer = setTimeout(check, 3000);
  });
}

/** Transfer a paper form or a withdrawal. Resolves with the values or undefined. */
function recordDialog(current, customer) {
  const choices = Object.fromEntries(PURPOSES.map((k) => [k, !!current?.choices[k]]));
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  return dialog((close) => {
    const name = h("input", { value: current?.signed_by || fmt.name(customer), maxlength: 200 });
    const date = h("input", { type: "date", value: today, max: today, required: true });
    return h("form", { onsubmit: (e) => { e.preventDefault(); close({ choices, signed_by: name.value, signed_on: date.value }); } },
      h("h2", t("consent.recordPaper")),
      h("p.muted", t("consent.recordHint")),
      h("div.consent-items", PURPOSES.map((k) => h("label.consent-item",
        h("input", { type: "checkbox", name: k, checked: choices[k], onchange: (e) => { choices[k] = e.target.checked; } }),
        h("span", h("strong", t(`consent.item.${k}`)))))),
      h("div.form-grid",
        h("label.field", h("span", t("consent.signedBy")), name),
        h("label.field", h("span", t("consent.signedOn")), date)),
      h("div.actions",
        h("button.btn", { type: "button", onclick: () => close() }, t("common.cancel")),
        h("button.btn.primary", { type: "submit" }, t("common.save"))));
  });
}

/** Printable form: blank for signing, or the recorded decision with the wording shown at the time. */
export async function consentPrintView(app, cid, blank) {
  const [customer, state] = await Promise.all([api.get(`/api/customers/${cid}`), api.get(`/api/customers/${cid}/consent`)]);
  const shop = session.shop || {};
  const given = state.current;
  let recorded = !!given && !blank;
  const sheet = h("article.consent-sheet");
  const lang = h("select", { "aria-label": t("l10n.language"), onchange: () => render() },
    getLanguages().map((l) => h("option", { value: l.code, selected: l.code === getLang() }, l.name)));

  async function render() {
    lang.hidden = recorded;
    pdf.hidden = !recorded;
    mode.querySelectorAll("button").forEach((b, i) => b.classList.toggle("active", recorded === !!i));
    const form = recorded ? given.wording : await api.get(`/api/consent-form?lang=${encodeURIComponent(lang.value)}`);
    clear(sheet,
      h("div.consent-head", fitLogo(h("img", { src: logoSrc(shop), alt: "", class: isDefaultLogo(shop) ? "wordmark" : "" }), "light"),
        h("strong", shop.name)),
      consentDocument(form, { name: fmt.name(customer), choices: recorded ? given.choices : null }),
      recorded ? h("p", statusLine(given)) : [
        h("div.signer-line", t("consent.signedBy")),
        h("div.signature", t("consent.signature"))]);
  }
  const mode = h("div.segmented",
    h("button", { type: "button", onclick: () => { recorded = false; render(); } }, t("consent.blankForm")),
    given && h("button", { type: "button", onclick: () => { recorded = true; render(); } }, t("consent.givenForm")));

  const pdf = h("a.btn", { href: `/api/customers/${cid}/consent/pdf`, download: "" }, t("consent.savePdf"));

  clear(app,
    h("div.report-toolbar.no-print",
      h("a.btn", { href: `#/customers/${cid}` }, `← ${fmt.name(customer)}`),
      mode, h("div", lang), pdf,
      h("button.btn.primary", { onclick: () => window.print() }, t("consent.printForm"))),
    !state.complete && h("div.notice.no-print", t("error.privacy_incomplete")),
    sheet);
  await render();
}
