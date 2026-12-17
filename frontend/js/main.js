// Einstiegspunkt: Hash-Router.
import { api } from "./api.js";
import { clear, h, toast } from "./ui.js";
import { customersView } from "./views/customers.js";
import { customerView } from "./views/customer.js";
import { fittingView } from "./views/fitting.js";
import { videoView } from "./views/video.js";
import { compareView } from "./views/compare.js";
import { reportView } from "./views/report.js";

const routes = [
  [/^#?\/?$/, customersView],
  [/^#\/customers\/(new|\d+)$/, customerView],
  [/^#\/fittings\/(\d+)$/, fittingView],
  [/^#\/videos\/(\d+)$/, videoView],
  [/^#\/compare\/([\d,]+)$/, compareView],
  [/^#\/report\/(\d+)$/, reportView],
];

const app = document.getElementById("app");
let cleanup = null;

async function render() {
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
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
      clear(app, h("div.empty", h("h2", "Fehler"), h("p", err.message), h("a.btn", { href: "#/" }, "Zur Übersicht")));
    }
    window.scrollTo(0, 0);
    return;
  }
  location.hash = "#/";
}

async function initShell() {
  try {
    const { shop } = await api.config();
    document.getElementById("shop-name").textContent = shop.name || "";
    if (shop.logo) document.getElementById("shop-logo").src = shop.logo;
    document.title = `Bike-Fitting · ${shop.name || ""}`;
  } catch (e) {
    toast("Server nicht erreichbar", "error");
  }
}

window.addEventListener("hashchange", render);
initShell();
render();
