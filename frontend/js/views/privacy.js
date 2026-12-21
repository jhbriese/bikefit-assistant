// Settings → General, data protection: address of the app, consent form, sending e-mails.
import { api } from "../api.js";
import { t } from "../i18n.js";
import { clear, h, toast } from "../ui.js";

export async function privacySection(root) {
  const state = await api.get("/api/admin/privacy");
  const field = (part, key, attrs = {}, wide = false) => h(`label.field${wide ? ".wide" : ""}`,
    h("span", t(`privacy.${LABELS[`${part}.${key}`] || key}`)),
    h("input", { value: state[part][key] ?? "", ...attrs, oninput: (e) => { state[part][key] = e.target.value; } }));
  const password = h("input", { type: "password", autocomplete: "new-password",
    placeholder: state.mail.has_password ? t("privacy.passwordSet") : "" });
  const testTo = h("input", { type: "email" });

  async function save() {
    try {
      const { has_password: _set, ...mail } = state.mail;
      const res = await api.put("/api/admin/privacy", {
        privacy: state.privacy,
        mail: { ...mail, port: Number(mail.port) || 587, password: password.value || null },
      });
      toast(t("common.saved"));
      return res;
    } catch (ex) { toast(ex.message, "error"); return null; }
  }
  const submit = async (e) => {
    e.preventDefault();
    if (await save()) privacySection(root);
  };
  async function test() {
    if (!testTo.value.trim()) return testTo.focus();
    if (!(await save())) return;
    try {
      await api.post("/api/admin/privacy/test-mail", { to: testTo.value.trim() });
      toast(t("privacy.testSent"));
    } catch (ex) { toast(ex.message, "error"); }
  }

  const saveButton = () => h("div.actions", h("button.btn.primary", { type: "submit" }, t("common.save")));
  clear(root, h("form", { onsubmit: submit },
    h("section.card",
      h("h2", t("privacy.link")),
      h("p.muted", t("privacy.linkHint")),
      h("div.form-grid", field("privacy", "public_url", { placeholder: t("privacy.publicUrlHint"), autocapitalize: "none", spellcheck: false }, true)),
      saveButton()),
    h("section.card",
      h("h2", t("privacy.form")),
      h("p.muted", t("privacy.formHint")),
      h("div.form-grid",
        field("privacy", "contact", {}, true),
        field("privacy", "host", { placeholder: t("privacy.hostedHint") }, true),
        field("privacy", "retention", {}, true),
        field("privacy", "authority"),
        field("privacy", "policy_url", { autocapitalize: "none", spellcheck: false })),
      saveButton()),
    h("section.card",
      h("h2", t("privacy.mail")),
      h("p.muted", t("privacy.mailHint")),
      h("div.form-grid",
        field("mail", "host", { autocapitalize: "none", spellcheck: false }),
        field("mail", "port", { inputmode: "numeric" }),
        h("label.field", h("span", t("privacy.security")),
          h("select", { onchange: (e) => { state.mail.security = e.target.value; } },
            ["starttls", "ssl", "none"].map((k) => h("option", { value: k, selected: k === state.mail.security }, t(`privacy.security.${k}`))))),
        field("mail", "username", { autocomplete: "off", autocapitalize: "none", spellcheck: false }),
        h("label.field", h("span", t("privacy.password")), password),
        field("mail", "sender", { type: "email" })),
      h("div.row.wrap.mail-test",
        h("label.field.grow", h("span", t("privacy.testTo")), testTo),
        h("button.btn", { type: "button", onclick: test }, t("privacy.test"))),
      saveButton()),
  ));
}

const LABELS = { "privacy.public_url": "publicUrl", "privacy.policy_url": "policyUrl", "privacy.host": "hosted" };
