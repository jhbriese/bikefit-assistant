// Kleine UI-Helfer ohne Framework.
import { locale, t } from "./i18n/index.js";

/** Element erzeugen: h("div.card#id", {onclick, ...}, ...kinder) */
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

export function debounce(fn, ms = 600) {
  let t, pending = null;
  const d = (...a) => {
    clearTimeout(t);
    pending = a;
    t = setTimeout(() => { pending = null; fn(...a); }, ms);
  };
  /** Ausstehenden Aufruf sofort ausführen (z. B. beim Verlassen der Seite). */
  d.flush = () => {
    clearTimeout(t);
    if (pending) { const a = pending; pending = null; fn(...a); }
  };
  return d;
}

export const fmt = {
  date: (s) => (s ? new Date(s).toLocaleDateString(locale()) : "–"),
  num: (v, d = 0) => (v == null || Number.isNaN(v) ? "–" : Number(v).toLocaleString(locale(), { maximumFractionDigits: d, minimumFractionDigits: d })),
  /** Zahl für ein Eingabefeld (Dezimaltrennzeichen der Sprache) */
  input: (v) => (locale().startsWith("de") ? String(v).replace(".", ",") : String(v)),
  name: (c) => [c.first_name, c.last_name].filter(Boolean).join(" ") || t("customer.noName"),
};

/** "12,5" -> 12.5 ; nicht-numerisch -> null */
export function parseNum(s) {
  if (s == null || s === "") return null;
  const n = Number(String(s).trim().replace(",", "."));
  return Number.isFinite(n) ? n : null;
}

/** Formularfelder aus einer Spezifikation erzeugen und gebündelt speichern. */
export function formFields(spec, values, onChange) {
  return spec.map((f) => {
    const val = values[f.key] ?? "";
    const common = {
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
    return h(`label.field${f.wide ? ".wide" : ""}`, h("span", f.label), input);
  });
}

/** Status in Worten */
export function statusText(v) {
  if (v.status === "processing") return t("status.processing", { p: Math.round((v.progress || 0) * 100) });
  return t(`status.${v.status}`);
}

/** Einordnung eines Werts relativ zum Zielbereich: "ok" | "low" | "high" | "" */
export function rate(value, target) {
  if (value == null || !target) return "";
  if (value < target[0]) return "low";
  if (value > target[1]) return "high";
  return "ok";
}
