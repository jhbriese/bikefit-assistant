// Show the analysis on a display PC ("casting").
// The state of the players (videos, frame, playback, speed, overlay) is sent to the server,
// which forwards it to the display. The chosen display stays active when switching between
// single and comparison view (sessionStorage).
import { api } from "./api.js";
import { t } from "./i18n.js";
import { clear, h, toast } from "./ui.js";

const KEY = "bikefit.cast";
const HEARTBEAT = 1000;   // ms – keep the position in sync during playback

function getTarget() {
  try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; }
}
function setTarget(d) {
  if (d) sessionStorage.setItem(KEY, JSON.stringify({ id: d.id, name: d.name }));
  else sessionStorage.removeItem(KEY);
}

/**
 * Button + menu for showing on a display. Returns {el, destroy}.
 * @param players  AnalysisPlayer[]
 * @param mode     "video" | "compare"
 */
export function castControl(players, mode) {
  let target = getTarget();
  let timer = null, beat = null, inflight = false, again = false, lastSent = "";

  const label = h("span");
  const icon = h("span.cast-icon");
  // screen symbol as SVG (some fonts lack the special character)
  icon.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="4" width="20" height="13" rx="2"/><path d="M8 21h8M12 17v4"/></svg>';
  const btn = h("button.btn.cast-btn", { type: "button", title: t("cast.hint"), onclick: (e) => { e.stopPropagation(); toggleMenu(); } },
    icon, label);
  const menu = h("div.cast-menu", { hidden: true });
  const el = h("div.cast", btn, menu);

  function render() {
    btn.classList.toggle("active", !!target);
    label.textContent = target ? t("cast.on", { name: target.name }) : t("cast.button");
  }

  function state() {
    return {
      mode,
      videos: players.map((p) => ({ id: p.meta.id, frame: p.frame, t: p.videoEl.currentTime, rev: p.analysis.rev || 0 })),
      playing: players.some((p) => p.playing),
      rate: players[0]?.videoEl.playbackRate || 0.5,
      overlay: players[0]?.overlay ?? true,
    };
  }

  async function send(force = false) {
    if (!target) return;
    if (inflight) { again = true; return; }
    const st = state();
    // send only on changes; during playback also at regular intervals (position, force)
    const sig = JSON.stringify({ ...st, videos: st.videos.map((v) => [v.id, v.rev, st.playing ? 0 : v.frame]) });
    if (!force && sig === lastSent) return;
    lastSent = sig;
    inflight = true;
    try {
      const res = await api.put(`/api/displays/${target.id}/state`, st);
      btn.classList.toggle("offline", !res.online);
      btn.title = res.online ? t("cast.hint") : t("cast.offline");
    } catch (e) {
      toast(e.message, "error");
      if (e.status === 404) stop(false);
    } finally {
      inflight = false;
      if (again) { again = false; send(); }
    }
  }
  const soon = () => { clearTimeout(timer); timer = setTimeout(() => send(), 40); };

  const events = ["play", "pause", "seeked", "ratechange"];
  function attach() {
    for (const p of players) for (const ev of events) p.videoEl.addEventListener(ev, soon);
    // overlay toggle, stepping through frames while paused, and heartbeat during playback
    let lastBeat = 0;
    beat = setInterval(() => {
      if (!players.some((p) => p.playing)) return send();
      if (Date.now() - lastBeat >= HEARTBEAT) { lastBeat = Date.now(); send(true); }
    }, HEARTBEAT / 4);
  }
  function detach() {
    for (const p of players) for (const ev of events) p.videoEl.removeEventListener(ev, soon);
    clearInterval(beat);
    clearTimeout(timer);
  }

  async function start(d) {
    target = d;
    setTarget(d);
    render();
    lastSent = "";
    await send(true);
  }

  async function stop(notify = true) {
    const old = target;
    target = null;
    setTarget(null);
    render();
    if (notify && old) await api.put(`/api/displays/${old.id}/state`, { mode: "idle" }).catch(() => {});
  }

  async function toggleMenu() {
    if (!menu.hidden) return closeMenu();
    clear(menu, h("div.muted.small", t("common.loading")));
    menu.hidden = false;
    document.addEventListener("click", closeMenu);
    let list = [];
    try { list = await api.get("/api/displays"); } catch (e) { clear(menu, h("div.form-error", e.message)); return; }
    clear(menu,
      list.length
        ? list.map((d) => h("button.cast-item", {
            type: "button", class: target?.id === d.id ? "active" : "",
            onclick: () => { closeMenu(); start(d); },
          }, h(`i.status-dot.${d.online ? "on" : "off"}`), d.name, h("small.muted", d.online ? t("cast.online") : t("cast.offlineShort"))))
        : h("div.muted.small", t("cast.none")),
      target && h("button.cast-item.stop", { type: "button", onclick: () => { closeMenu(); stop(); } }, t("cast.stop")));
  }
  function closeMenu() {
    menu.hidden = true;
    document.removeEventListener("click", closeMenu);
  }

  render();
  attach();
  if (target) send(true);

  return { el, destroy: () => { detach(); closeMenu(); } };
}
