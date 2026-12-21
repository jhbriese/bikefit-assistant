// Video player with overlay and frame-accurate control.
import { h } from "./ui.js";
import { computeAngles, drawPose, jointPositions } from "./overlay.js";
import { api } from "./api.js";

/** base: "/api/videos" (signed in) or "/api/display/videos" (display PC) */
export async function loadVideoData(id, base = "/api/videos") {
  const [video, pose, analysis] = await Promise.all([
    api.get(`${base}/${id}`),
    api.get(`${base}/${id}/pose.json`),
    api.get(`${base}/${id}/analysis.json`),
  ]);
  return { video, pose, analysis, base };
}

export class AnalysisPlayer {
  constructor({ video, pose, analysis, base = "/api/videos" }) {
    this.meta = video;
    this.pose = pose;
    this.analysis = analysis;
    this.fps = analysis.fps || pose.fps || 30;
    this.overlay = true;
    this.frame = 0;
    this.listeners = new Set();
    this.clickToPlay = true;
    /** Moved points (not saved yet): {frame, points: {name: [x, y]}} */
    this.edits = null;
    this.editing = false;
    this.activeJoint = null;

    this.videoEl = h("video", {
      src: `${base}/${video.id}/video.mp4`,
      playsinline: true, muted: true, preload: "auto",
    });
    this.videoEl.setAttribute("playsinline", "");
    this.videoEl.setAttribute("webkit-playsinline", "");
    this.videoEl.muted = true;
    this.canvas = h("canvas");
    this.el = h("div.player", this.videoEl, this.canvas);
    this.el.addEventListener("click", () => { if (this.clickToPlay) this.toggle(); });

    this._resize = new ResizeObserver(() => this.redraw());
    this._resize.observe(this.el);
    this.videoEl.addEventListener("loadeddata", () => this.redraw());
    this.videoEl.addEventListener("seeked", () => this._update(this.videoEl.currentTime));
    this.videoEl.addEventListener("play", () => this._loop());
    this.videoEl.addEventListener("pause", () => this._update(this.videoEl.currentTime));
  }

  get playing() { return !this.videoEl.paused && !this.videoEl.ended; }
  get frameCount() { return this.pose.frames.length; }

  onFrame(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }

  play() { return this.videoEl.play().catch(() => {}); }
  pause() { this.videoEl.pause(); }
  toggle() { this.playing ? this.pause() : this.play(); }
  setRate(r) { this.videoEl.playbackRate = r; }
  setOverlay(on) { this.overlay = on; this.redraw(); }

  seekFrame(n) {
    n = Math.max(0, Math.min(this.frameCount - 1, Math.round(n)));
    this.pause();
    this.frame = n;
    // seek to the middle of the frame -> unambiguous picture
    this.videoEl.currentTime = (n + 0.5) / this.fps;
    this.redraw();
    this._emit();
  }
  step(d) { this.seekFrame(this.frame + d); }

  /** Next/previous bottom dead centre (max. knee extension; from behind: of the right leg). */
  jumpBDC(dir = 1) {
    const bdcs = (this.analysis.cycles || []).map((c) => c.bdc);
    if (!bdcs.length) return;
    const next = dir > 0 ? bdcs.find((b) => b > this.frame) ?? bdcs[0]
                         : [...bdcs].reverse().find((b) => b < this.frame) ?? bdcs.at(-1);
    this.seekFrame(next);
  }

  /** Frame data including moves that have not been saved yet. */
  frameData(i = this.frame) {
    const fr = this.pose.frames[i];
    if (!fr || !this.edits || this.edits.frame !== i) return fr;
    const out = fr.slice();
    const kpIndex = this.pose._kpIndex ??= Object.fromEntries(this.pose.keypoints.map((k, j) => [k, j]));
    for (const [name, [x, y]] of Object.entries(this.edits.points)) {
      const k = kpIndex[name] * 3;
      out[k] = x; out[k + 1] = y; out[k + 2] = 1;
    }
    return out;
  }

  anglesAt(i = this.frame) {
    if (this.edits && this.edits.frame === i) return computeAngles(this.pose, this.frameData(i), this.analysis.side, this.analysis.reference);
    const out = {};
    for (const [k, arr] of Object.entries(this.analysis.angles)) out[k] = arr[i];
    return out;
  }

  _loop() {
    const v = this.videoEl;
    if (v.requestVideoFrameCallback) {
      const cb = (_now, meta) => {
        this._update(meta.mediaTime);
        if (this.playing) v.requestVideoFrameCallback(cb);
      };
      v.requestVideoFrameCallback(cb);
    } else {
      const tick = () => {
        this._update(v.currentTime);
        if (this.playing) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }
  }

  _update(t) {
    const f = Math.max(0, Math.min(this.frameCount - 1, Math.floor(t * this.fps + 0.01)));
    if (f !== this.frame || !this.playing) {
      this.frame = f;
      this.redraw();
      this._emit();
    }
  }

  _emit() { for (const fn of this.listeners) fn(this.frame, this); }

  /** Screen rectangle of the video inside the element (CSS pixels). */
  get rect() { return this._rect(this.el.clientWidth, this.el.clientHeight); }

  /** Closest joint of the measured side at a position (CSS pixels relative to the element). */
  jointAt(x, y, radius = 32) {
    const P = jointPositions(this.pose, this.frameData(), this.analysis.side, this.rect);
    let best = null, bestD = radius;
    for (const [name, p] of Object.entries(P)) {
      if (!p) continue;
      const d = Math.hypot(p[0] - x, p[1] - y);
      if (d < bestD) { best = name; bestD = d; }
    }
    return best;
  }

  /** CSS pixels -> normalised image coordinates (0..1). */
  toNorm(x, y) {
    const r = this.rect;
    return [(x - r.x) / r.w, (y - r.y) / r.h];
  }

  /** Area of the video picture inside the element (object-fit: contain). */
  _rect(cw, ch) {
    const vw = this.videoEl.videoWidth || this.pose.width;
    const vh = this.videoEl.videoHeight || this.pose.height;
    const s = Math.min(cw / vw, ch / vh);
    const w = vw * s, hh = vh * s;
    return { x: (cw - w) / 2, y: (ch - hh) / 2, w, h: hh };
  }

  redraw() {
    const dpr = window.devicePixelRatio || 1;
    const cw = this.el.clientWidth, ch = this.el.clientHeight;
    if (!cw || !ch) return;
    if (this.canvas.width !== Math.round(cw * dpr) || this.canvas.height !== Math.round(ch * dpr)) {
      this.canvas.width = Math.round(cw * dpr);
      this.canvas.height = Math.round(ch * dpr);
    }
    const ctx = this.canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cw, ch);
    if (!this.overlay) return;
    const edited = this.edits?.frame === this.frame ? new Set(Object.keys(this.edits.points).map((k) => (this.analysis.side ? k.replace(/^(left|right)_/, "") : k))) : null;
    drawPose(ctx, this.pose, this.frame, this.analysis.side, this.anglesAt(), this._rect(cw, ch), {
      frame: this.frameData(), editing: this.editing, active: this.activeJoint, edited,
    });
  }

  destroy() {
    this._resize.disconnect();
    this.pause();
    this.videoEl.removeAttribute("src");
    this.videoEl.load();
  }
}
