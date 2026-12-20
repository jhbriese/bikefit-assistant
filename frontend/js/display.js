// Display PC: shows what is currently being analysed on the tablet/analysis PC.
// Sign-in by API key: display.html#key=bfd_… (removed from the address afterwards).
import { api } from "./api.js";
import { getLang, initLang, t } from "./i18n.js";
import { themeColors } from "./overlay.js";
import { AnalysisPlayer, loadVideoData } from "./player.js";
import { registerServiceWorker } from "./pwa.js";
import { APP_NAME, fitLogo, isDefaultLogo, logoSrc } from "./shell.js";
import { clear, h } from "./ui.js";
import { LIVE_ANGLES } from "./views/shared.js";

const BASE = "/api/display/videos";
const root = document.getElementById("display");
const status = h("div.d-status");
const fsBtn = h("button.btn.d-fs", { type: "button", onclick: () => toggleFullscreen() });

let me = null;
let es = null;
let players = [];
let shownKey = "";     // which videos (incl. analysis revision) are currently set up
let buildToken = 0;
let lastState = null;

// --------------------------------------------------------------------------- start / sign-in

async function init() {
  const st = await api.get("/api/auth/status").catch(() => null);
  await initLang(st);
  registerServiceWorker();
  document.body.append(status, fsBtn);
  fsBtn.textContent = t("display.fullscreen");
  setupChrome();

  const key = new URLSearchParams(location.hash.slice(1)).get("key");
  if (key) {
    history.replaceState(null, "", location.pathname);  // do not leave the key in the address bar
    return login(key);
  }
  connect();
}

async function login(key) {
  try {
    await api.post("/api/display/login", { key });
    connect();
  } catch (e) {
    showKeyForm(e.message);
  }
}

async function connect() {
  setStatus("connecting");
  let res;
  try {
    res = await fetch("/api/display/me", { headers: { "X-Lang": getLang() } });
  } catch {
    setStatus("offline");
    return setTimeout(connect, 5000);
  }
  if (res.status === 401) return showKeyForm();
  if (!res.ok) { setStatus("offline"); return setTimeout(connect, 5000); }
  me = await res.json();
  document.title = `${APP_NAME} · ${me.name}`;
  showIdle();
  openStream();
}

function openStream() {
  es?.close();
  es = new EventSource("/api/display/stream");
  es.onopen = () => setStatus("online");
  es.addEventListener("state", (e) => applyState(JSON.parse(e.data)));
  es.addEventListener("revoked", () => {
    es.close();
    destroyPlayers();
    showKeyForm(t("display.revoked"));
  });
  es.onerror = () => {
    setStatus("offline");
    // the browser reconnects by itself; if the connection is closed for good (e.g. 401), check again
    if (es.readyState === EventSource.CLOSED) setTimeout(connect, 3000);
  };
}

function showKeyForm(message) {
  es?.close();
  setStatus("");
  const input = h("input", { type: "password", autocomplete: "off", placeholder: "bfd_…", required: true });
  clear(root, h("div.d-center",
    h("form.card.d-keyform", { onsubmit: (e) => { e.preventDefault(); login(input.value.trim()); } },
      h("h1", t("display.setupTitle")),
      h("p.muted", t("display.setupHint")),
      message && h("p.form-error", message),
      h("label.field", h("span", t("display.key")), input),
      h("button.btn.primary", { type: "submit" }, t("display.connect")))));
  input.focus();
}

// --------------------------------------------------------------------------- content

function showIdle() {
  destroyPlayers();
  const shop = me?.shop || {};
  const logo = fitLogo(h("img", { src: logoSrc(shop, "dark"), alt: "", class: isDefaultLogo(shop) ? "wordmark" : "" }), "dark");
  clear(root, h("div.d-center.d-idle",
    logo,
    !isDefaultLogo(shop) && h("div.d-app", APP_NAME),
    h("p", t("display.idle")),
    h("small.muted", me?.name || "")));
}

async function applyState(st) {
  lastState = st;
  if (st.mode === "idle" || !st.videos?.length) {
    shownKey = "";
    return showIdle();
  }
  const key = `${st.mode}|${st.videos.map((v) => `${v.id}:${v.rev}`).join(",")}`;
  if (key !== shownKey) {
    shownKey = key;
    const token = ++buildToken;
    try {
      await build(st, token);
    } catch (e) {
      if (token === buildToken) clear(root, h("div.d-center", h("p.form-error", e.message)));
      shownKey = "";
      return;
    }
    if (token !== buildToken) return;
  }
  sync(lastState);
}

async function build(st, token) {
  const datas = await Promise.all(st.videos.map((v) => loadVideoData(v.id, BASE)));
  if (token !== buildToken) return;
  destroyPlayers();
  players = datas.map((d) => {
    const p = new AnalysisPlayer(d);
    p.clickToPlay = false;
    return p;
  });
  const colors = themeColors();
  const css = getComputedStyle(document.documentElement);
  const vColors = [1, 2, 3, 4].map((i) => css.getPropertyValue(`--v${i}`).trim());

  if (st.mode === "video") {
    const p = players[0];
    const values = {};
    const panel = h("aside.d-panel",
      h("div.d-title", h("strong", p.meta.label), p.meta.notes && h("small", p.meta.notes)),
      h("div.d-angles", LIVE_ANGLES.map((k) =>
        h("div.d-angle", { style: { "--c": colors[k] } }, h("span", t(`angle.${k}`)), (values[k] = h("strong", "–"))))));
    p.onFrame((f) => {
      const a = p.anglesAt(f);
      for (const k in values) values[k].textContent = a[k] == null ? "–" : `${Math.round(a[k])}°`;
    });
    clear(root, h("div.d-stage.single", h("div.player-frame", p.el), panel));
  } else {
    clear(root, h(`div.d-stage.multi.n${players.length}`, players.map((p, i) => {
      const live = h("div.mini-angles");
      p.onFrame((f) => {
        const a = p.anglesAt(f);
        clear(live, LIVE_ANGLES.map((k) =>
          h("span", { style: { "--c": colors[k] } }, `${t(`angle.${k}`)} `, h("b", a[k] == null ? "–" : `${Math.round(a[k])}°`))));
      });
      return h("div.d-tile", { style: { "--vc": vColors[i] } },
        h("div.tile-head", h("i.dot"), h("strong", p.meta.label), p.meta.notes ? h("small", p.meta.notes) : null),
        h("div.player-frame", p.el),
        live);
    })));
  }
}

/** Bring playback in line with the state of the controlling device. */
function sync(st) {
  if (!st || !players.length) return;
  const lag = Math.min(0.5, Math.max(0, Date.now() / 1000 - (st.server_time || 0)));
  players.forEach((p, i) => {
    const v = st.videos[i];
    if (!v) return;
    if (p.videoEl.playbackRate !== st.rate) p.setRate(st.rate);
    if (p.overlay !== st.overlay) p.setOverlay(st.overlay);
    if (st.playing) {
      const target = v.t + lag * st.rate;
      if (Math.abs(p.videoEl.currentTime - target) > 0.3) p.videoEl.currentTime = target;
      if (!p.playing) p.play();
    } else {
      if (p.playing) p.pause();
      if (p.frame !== v.frame || Math.abs(p.videoEl.currentTime - (v.frame + 0.5) / p.fps) > 0.5 / p.fps) p.seekFrame(v.frame);
    }
  });
}

function destroyPlayers() {
  players.forEach((p) => p.destroy());
  players = [];
}

// --------------------------------------------------------------------------- controls

function setStatus(s) {
  status.dataset.state = s;
  status.textContent = s ? t(`display.status.${s}`) : "";
}

function toggleFullscreen() {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen?.().catch(() => {});
}

function setupChrome() {
  // show the full-screen button only when the mouse moves
  let hideTimer;
  const show = () => {
    document.body.classList.add("show-ui");
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => document.body.classList.remove("show-ui"), 3000);
  };
  document.addEventListener("pointermove", show);
  document.addEventListener("dblclick", toggleFullscreen);
  document.addEventListener("fullscreenchange", () => {
    fsBtn.textContent = document.fullscreenElement ? t("display.exitFullscreen") : t("display.fullscreen");
  });
  // keep the screen on (only available over HTTPS)
  const wake = () => navigator.wakeLock?.request("screen").catch(() => {});
  wake();
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && wake());
}

init();
