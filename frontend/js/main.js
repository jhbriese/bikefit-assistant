// Entry point: language, sign-in check, hash router.
import { api } from "./api.js";
import { initLang, t } from "./i18n.js";
import { registerServiceWorker } from "./pwa.js";
import { session } from "./session.js";
import { applyShop } from "./shell.js";
import { clear, h, nav, toast } from "./ui.js";
import { customersView } from "./views/customers.js";
import { customerView } from "./views/customer.js";
import { consentPrintView } from "./views/consent.js";
import { fittingView } from "./views/fitting.js";
import { videoView } from "./views/video.js";
import { compareView } from "./views/compare.js";
import { reportView } from "./views/report.js";
import { loginView } from "./views/login.js";
import { usersView } from "./views/users.js";
import { accountView } from "./views/account.js";
import { settingsView } from "./views/settings.js";
import { smartfitView } from "./views/smartfit.js";

const routes = [
  [/^#?\/?$/, customersView],
  [/^#\/customers\/(new|\d+)$/, customerView],
  [/^#\/consent\/(\d+)(?:\/(blank))?$/, consentPrintView],
  [/^#\/import(?:\/(\d+))?$/, smartfitView],
  [/^#\/fittings\/(\d+)$/, fittingView],
  [/^#\/videos\/(\d+)$/, videoView],
  [/^#\/compare\/([\d,]+)$/, compareView],
  [/^#\/report\/(\d+)$/, reportView],
  [/^#\/users$/, usersView],
  [/^#\/account$/, accountView],
  [/^#\/settings(?:\/(general|fitting|displays|localization))?$/, settingsView],
];

const app = document.getElementById("app");
let cleanup = null;

function runCleanup() {
  nav.guard = null;
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
}

// leaving a view with unsaved changes has to be confirmed; otherwise the old address is restored
let shown = location.hash;
async function onHashChange() {
  if (location.hash === shown) return;
  if (nav.guard && !(await nav.guard())) {
    location.hash = shown;
    return;
  }
  render();
}

async function render() {
  runCleanup();
  shown = location.hash;
  if (!session.user) return showLogin();
  const hash = location.hash || "#/";
  document.body.dataset.route = hash.split("/")[1] || "home";
  for (const [re, view] of routes) {
    const m = hash.match(re);
    if (!m) continue;
    clear(app, h("div.loading", t("common.loading")));
    try {
      cleanup = (await view(app, ...m.slice(1))) || null;
    } catch (err) {
      console.error(err);
      if (!session.user) return;
      clear(app, h("div.empty", h("h2", t("common.error")), h("p", err.message), h("a.btn", { href: "#/" }, t("common.toOverview"))));
    }
    window.scrollTo(0, 0);
    return;
  }
  location.hash = "#/";
}

function showLogin() {
  document.body.dataset.route = "login";
  renderUserMenu();
  loginView(app, session.setupRequired, (user) => {
    session.user = user;
    session.setupRequired = false;
    renderUserMenu();
    render();
  });
}

function renderUserMenu() {
  const nav = document.getElementById("nav");
  const u = session.user;
  if (!u) return clear(nav);
  clear(nav,
    h("a", { href: "#/" }, t("nav.customers")),
    u.role === "admin" && h("a", { href: "#/users" }, t("nav.users")),
    u.role === "admin" && h("a", { href: "#/settings" }, t("nav.settings")),
    h("a.user", { href: "#/account", title: t("account.title") }, h("span.avatar.small", initials(u)), h("span.uname", u.display_name)),
    h("button.linklike", { onclick: logout }, t("nav.logout")));
}

const initials = (u) => (u.display_name || u.username).split(/\s+/).map((w) => w[0]).join("").slice(0, 2);

async function logout() {
  await api.post("/api/auth/logout").catch(() => {});
  session.user = null;
  location.hash = "#/";
  showLogin();
}

window.addEventListener("auth:required", () => {
  if (!session.user) return;
  session.user = null;
  runCleanup();
  toast(t("login.again"), "error");
  showLogin();
});

// texts were changed in the settings
window.addEventListener("i18n:changed", () => session.user && renderUserMenu());

async function init() {
  let st;
  try {
    st = await api.get("/api/auth/status");
  } catch {
    await initLang();
    toast(t("common.serverDown"), "error");
    return;
  }
  await initLang(st);
  registerServiceWorker();
  session.user = st.user;
  session.setupRequired = st.setup_required;
  applyShop(st.shop);
  renderUserMenu();
  window.addEventListener("hashchange", onHashChange);
  window.addEventListener("beforeunload", (e) => { if (nav.guard) e.preventDefault(); });
  render();
}

init();
