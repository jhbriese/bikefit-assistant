// Einstiegspunkt: Anmeldung prüfen, Hash-Router.
import { api } from "./api.js";
import { session } from "./session.js";
import { clear, h, toast } from "./ui.js";
import { customersView } from "./views/customers.js";
import { customerView } from "./views/customer.js";
import { fittingView } from "./views/fitting.js";
import { videoView } from "./views/video.js";
import { compareView } from "./views/compare.js";
import { reportView } from "./views/report.js";
import { loginView } from "./views/login.js";
import { usersView } from "./views/users.js";
import { accountView } from "./views/account.js";

const routes = [
  [/^#?\/?$/, customersView],
  [/^#\/customers\/(new|\d+)$/, customerView],
  [/^#\/fittings\/(\d+)$/, fittingView],
  [/^#\/videos\/(\d+)$/, videoView],
  [/^#\/compare\/([\d,]+)$/, compareView],
  [/^#\/report\/(\d+)$/, reportView],
  [/^#\/users$/, usersView],
  [/^#\/account$/, accountView],
];

const app = document.getElementById("app");
let cleanup = null;

function runCleanup() {
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
}

async function render() {
  runCleanup();
  if (!session.user) return showLogin();
  const hash = location.hash || "#/";
  document.body.dataset.route = hash.split("/")[1] || "home";
  for (const [re, view] of routes) {
    const m = hash.match(re);
    if (!m) continue;
    clear(app, h("div.loading", "Lädt …"));
    try {
      cleanup = (await view(app, ...m.slice(1))) || null;
    } catch (err) {
      console.error(err);
      if (!session.user) return;
      clear(app, h("div.empty", h("h2", "Fehler"), h("p", err.message), h("a.btn", { href: "#/" }, "Zur Übersicht")));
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
    h("a", { href: "#/" }, "Kunden"),
    u.role === "admin" && h("a", { href: "#/users" }, "Benutzer"),
    h("a.user", { href: "#/account", title: "Mein Konto" }, h("span.avatar.small", initials(u)), h("span.uname", u.display_name)),
    h("button.linklike", { onclick: logout }, "Abmelden"));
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
  toast("Bitte erneut anmelden", "error");
  showLogin();
});

async function init() {
  try {
    const st = await api.get("/api/auth/status");
    session.user = st.user;
    session.setupRequired = st.setup_required;
    session.shop = st.shop;
    document.getElementById("shop-name").textContent = st.shop.name || "";
    if (st.shop.logo) document.getElementById("shop-logo").src = st.shop.logo;
    document.title = `Bike-Fitting · ${st.shop.name || ""}`;
  } catch {
    toast("Server nicht erreichbar", "error");
    return;
  }
  renderUserMenu();
  window.addEventListener("hashchange", render);
  render();
}

init();
