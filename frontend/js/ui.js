// Small UI helpers without a framework.
import { locale, t } from "./i18n.js";

/** Create an element: h("div.card#id", {onclick, ...}, ...children) */
export function h(sel, attrs, ...children) {
  if (attrs == null || typeof attrs !== "object" || attrs instanceof Node || Array.isArray(attrs)) {
    if (attrs != null) children.unshift(attrs);
    attrs = {};
  }
  const [, tag = "div", rest = ""] = sel.match(/^([a-z0-9-]*)(.*)$/i);
  const el = document.createElement(tag || "div");
  for (const part of rest.match(/[.#][^.#]+/g) || []) {
    if (part[0] === ".") el.classList.add(part.slice(1));
    else el.id = part.slice(1);
  }
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className += " " + v;
    else if (k === "style" && typeof v === "object") {
      for (const [p, val] of Object.entries(v)) {
        if (p.startsWith("--")) el.style.setProperty(p, val);
        else el.style[p] = val;
      }
    }
    else if (k in el && k !== "list" && k !== "type") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  append(el, children);
  return el;
}

function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
}

export function clear(el, ...children) {
  el.replaceChildren();
  append(el, children);
  return el;
}

export function toast(msg, type = "info") {
  let box = document.getElementById("toasts");
  if (!box) document.body.append((box = h("div#toasts")));
  const t = h(`div.toast.${type}`, msg);
  box.append(t);
  setTimeout(() => t.classList.add("hide"), type === "error" ? 6000 : 2500);
  setTimeout(() => t.remove(), type === "error" ? 6500 : 3000);
}

export function confirmDialog(text, okLabel = t("common.delete")) {
  return new Promise((resolve) => {
    const close = (v) => { dlg.remove(); resolve(v); };
    const dlg = h("div.modal-backdrop",
      h("div.modal",
        h("p", text),
        h("div.actions",
          h("button.btn", { onclick: () => close(false) }, t("common.cancel")),
          h("button.btn.danger", { onclick: () => close(true) }, okLabel))));
    document.body.append(dlg);
  });
}

/** A view with unsaved changes sets nav.guard = async () => may leave (true/false); see main.js. */
export const nav = { guard: null };

/** Dialog with own content; build(close) returns the elements, close(value) ends it. */
export function dialog(build) {
  return new Promise((resolve) => {
    const close = (v) => { dlg.remove(); resolve(v); };
    const dlg = h("div.modal-backdrop", h("div.modal.wide", build(close)));
    document.body.append(dlg);
    dlg.querySelector("input:not([type=checkbox])")?.focus();
  });
}

/** Ask before a permanent deletion: the name has to be typed. */
export function confirmTyped(text, name, okLabel = t("common.delete")) {
  const norm = (s) => s.trim().replace(/\s+/g, " ").toLocaleLowerCase();
  return dialog((close) => {
    const ok = h("button.btn.danger", { type: "submit", disabled: true }, okLabel);
    const input = h("input", { autocomplete: "off", oninput: () => { ok.disabled = norm(input.value) !== norm(name); } });
    return h("form", { onsubmit: (e) => { e.preventDefault(); if (!ok.disabled) close(true); } },
      h("p", text),
      h("label.field", h("span", t("customer.deleteType", { name })), input),
      h("div.actions", h("button.btn", { type: "button", onclick: () => close(false) }, t("common.cancel")), ok));
  });
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast(t("displays.copied"));
  } catch {
    window.prompt(t("displays.copyManual"), text);   // e.g. no access to the clipboard without HTTPS
  }
}

export function debounce(fn, ms = 600) {
  let t, pending = null;
  const d = (...a) => {
    clearTimeout(t);
    pending = a;
    t = setTimeout(() => { pending = null; fn(...a); }, ms);
  };
  /** Run a pending call immediately (e.g. when leaving the page). */
  d.flush = () => {
    clearTimeout(t);
    if (pending) { const a = pending; pending = null; fn(...a); }
  };
  return d;
}

export const fmt = {
  date: (s) => (s ? new Date(s).toLocaleDateString(locale()) : "–"),
  num: (v, d = 0) => (v == null || Number.isNaN(v) ? "–" : Number(v).toLocaleString(locale(), { maximumFractionDigits: d, minimumFractionDigits: d })),
  /** Number for an input field (decimal separator of the language) */
  input: (v) => String(v).replace(".", (1.5).toLocaleString(locale()).includes(",") ? "," : "."),
  name: (c) => [c.first_name, c.last_name].filter(Boolean).join(" ") || t("customer.noName"),
};

/** "12,5" -> 12.5 ; not numeric -> null */
export function parseNum(s) {
  if (s == null || s === "") return null;
  const n = Number(String(s).trim().replace(",", "."));
  return Number.isFinite(n) ? n : null;
}

/** Create form fields from a specification and save them together. */
export function formFields(spec, values, onChange) {
  return spec.map((f) => {
    if (f.heading) return h("div.wide.form-heading", h("h3", f.heading), f.hint && h("p.muted.small", f.hint));
    const val = values[f.key] ?? "";
    const common = {
      disabled: !!f.disabled,
      name: f.key,
      oninput: (e) => onChange(f.key, f.type === "number" ? parseNum(e.target.value) : e.target.value),
    };
    let input;
    if (f.type === "textarea") input = h("textarea", { ...common, rows: f.rows || 3, value: val, placeholder: f.placeholder || "" });
    else if (f.type === "select") input = h("select", common, f.options.map((o) => {
      const [v, l] = Array.isArray(o) ? o : [o, o];
      return h("option", { value: v, selected: v === val }, l || "–");
    }));
    else input = h("input", {
      ...common,
      type: f.type === "number" ? "text" : f.type || "text",
      inputmode: f.type === "number" ? "decimal" : undefined,
      value: f.type === "number" && val !== "" && val != null ? fmt.input(val) : val,
      placeholder: f.placeholder || "",
    });
    return h(`label.field${f.wide ? ".wide" : ""}`, h("span", f.label), input, f.hint && h("small.muted", f.hint));
  });
}

/** Status in words */
export function statusText(v) {
  if (v.status === "processing") return t("status.processing", { p: Math.round((v.progress || 0) * 100) });
  return t(`status.${v.status}`);
}

/** Rating of a value relative to the target range: "ok" | "low" | "high" | "" */
export function rate(value, target) {
  if (value == null || !target) return "";
  if (value < target[0]) return "low";
  if (value > target[1]) return "high";
  return "ok";
}
