// Videoplayer mit Overlay und bildgenauer Steuerung.
import { h } from "./ui.js";
import { drawPose } from "./overlay.js";
import { api } from "./api.js";

export async function loadVideoData(id) {
  const [video, pose, analysis] = await Promise.all([
    api.get(`/api/videos/${id}`),
    api.get(`/api/videos/${id}/pose.json`),
    api.get(`/api/videos/${id}/analysis.json`),
  ]);
  return { video, pose, analysis };
}

export class AnalysisPlayer {
  constructor({ video, pose, analysis }) {
    this.meta = video;
    this.pose = pose;
    this.analysis = analysis;
    this.fps = analysis.fps || pose.fps || 30;
    this.overlay = true;
    this.frame = 0;
    this.listeners = new Set();

    this.videoEl = h("video", {
      src: `/api/videos/${video.id}/video.mp4`,
      playsinline: true, muted: true, preload: "auto",
    });
    this.videoEl.setAttribute("playsinline", "");
    this.videoEl.setAttribute("webkit-playsinline", "");
    this.videoEl.muted = true;
    this.canvas = h("canvas");
    this.el = h("div.player", this.videoEl, this.canvas);
    this.el.addEventListener("click", () => this.toggle());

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
    // Mitte des Frames ansteuern -> eindeutiges Bild
    this.videoEl.currentTime = (n + 0.5) / this.fps;
    this.redraw();
    this._emit();
  }
  step(d) { this.seekFrame(this.frame + d); }

  /** Nächster/vorheriger unterer Totpunkt (max. Kniestreckung). */
  jumpBDC(dir = 1) {
    const bdcs = (this.analysis.cycles || []).map((c) => c.bdc);
    if (!bdcs.length) return;
    const next = dir > 0 ? bdcs.find((b) => b > this.frame) ?? bdcs[0]
                         : [...bdcs].reverse().find((b) => b < this.frame) ?? bdcs.at(-1);
    this.seekFrame(next);
  }

  anglesAt(i = this.frame) {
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

  /** Bildbereich des Videos innerhalb des Elements (object-fit: contain). */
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
    drawPose(ctx, this.pose, this.frame, this.analysis.side, this.anglesAt(), this._rect(cw, ch));
  }

  destroy() {
    this._resize.disconnect();
    this.pause();
    this.videoEl.removeAttribute("src");
    this.videoEl.load();
  }
}
