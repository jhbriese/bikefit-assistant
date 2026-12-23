// Move joint points with mouse or finger.
// In edit mode the video is paused; a point is grabbed and dragged.
// A loupe magnifies the area under the finger.
import { keypointName } from "./overlay.js";
import { h } from "./ui.js";

/** Loupe size (CSS pixels) and magnification. On tablets/phones it is larger and shows a bigger section,
 *  because the finger covers the point. */
function loupeSize(playerWidth) {
  const touch = matchMedia("(pointer: coarse)").matches;
  return touch
    ? { size: Math.round(Math.min(260, Math.max(170, playerWidth * 0.36))), zoom: 2.2 }
    : { size: 150, zoom: 3 };
}

export class PoseEditor {
  /**
   * @param player  AnalysisPlayer
   * @param onChange called after every change (e.g. to enable buttons)
   */
  constructor(player, onChange = () => {}, mayDiscard = async () => true) {
    this.player = player;
    this.onChange = onChange;
    this.mayDiscard = mayDiscard;
    this.drag = null;
    this.loupe = h("canvas.loupe", { hidden: true });
    player.el.append(this.loupe);
    this._down = (e) => this.down(e);
    this._move = (e) => this.move(e);
    this._up = (e) => this.up(e);
    this._hover = (e) => this.hover(e);
  }

  get active() { return this.player.editing; }
  get pending() { return this.player.edits && Object.keys(this.player.edits.points).length ? this.player.edits : null; }

  enable() {
    const p = this.player;
    p.pause();
    p.editing = true;
    p.clickToPlay = false;
    p.setOverlay(true);
    p.el.classList.add("editing");
    p.el.addEventListener("pointerdown", this._down);
    p.el.addEventListener("pointermove", this._hover);
    p.redraw();
  }

  disable() {
    const p = this.player;
    this.discard();
    p.editing = false;
    p.clickToPlay = true;
    p.activeJoint = null;
    p.el.classList.remove("editing");
    p.el.removeEventListener("pointerdown", this._down);
    p.el.removeEventListener("pointermove", this._hover);
    p.redraw();
  }

  discard() {
    this.player.edits = null;
    this.player.redraw();
    this.player._emit();
    this.onChange();
  }

  _pos(e) {
    const r = this.player.el.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  }

  hover(e) {
    if (this.drag || e.pointerType !== "mouse") return;
    const name = this.player.jointAt(...this._pos(e), 20);
    this.player.el.style.cursor = name ? "grab" : "";
  }

  down(e) {
    const p = this.player;
    if (p.playing) p.pause();
    const [x, y] = this._pos(e);
    // fingers cover the point -> larger catch radius
    const name = p.jointAt(x, y, e.pointerType === "mouse" ? 20 : 40);
    if (!name) return;
    e.preventDefault();
    // corrections always apply to one frame: unsaved points of another frame are only dropped after asking
    if (this.pending && p.edits.frame !== p.frame) {
      this.mayDiscard().then((ok) => ok && this.discard());
      return;
    }
    if (p.edits && p.edits.frame !== p.frame) p.edits = null;
    p.edits ??= { frame: p.frame, points: {} };
    const pos = p.rect;
    const kp = keypointName(p.analysis.side, name);
    const fr = p.frameData();
    const k = p.pose.keypoints.indexOf(kp) * 3;
    // remember the distance finger <-> point so that the point does not jump under the finger
    const px = pos.x + fr[k] * pos.w, py = pos.y + fr[k + 1] * pos.h;
    this.drag = { kp, name, dx: px - x, dy: py - y, id: e.pointerId };
    p.activeJoint = name;
    p.el.setPointerCapture(e.pointerId);
    p.el.addEventListener("pointermove", this._move);
    p.el.addEventListener("pointerup", this._up);
    p.el.addEventListener("pointercancel", this._up);
    p.el.style.cursor = "grabbing";
    this.move(e);
  }

  move(e) {
    if (!this.drag || e.pointerId !== this.drag.id) return;
    e.preventDefault();
    const p = this.player;
    const [x, y] = this._pos(e);
    const cx = x + this.drag.dx, cy = y + this.drag.dy;
    const [nx, ny] = p.toNorm(cx, cy);
    p.edits.points[this.drag.kp] = [clamp(nx), clamp(ny)];
    p.redraw();
    p._emit();
    this._drawLoupe(cx, cy, x);
  }

  up(e) {
    if (!this.drag || e.pointerId !== this.drag.id) return;
    const p = this.player;
    p.el.releasePointerCapture?.(e.pointerId);
    p.el.removeEventListener("pointermove", this._move);
    p.el.removeEventListener("pointerup", this._up);
    p.el.removeEventListener("pointercancel", this._up);
    p.el.style.cursor = "";
    this.drag = null;
    p.activeJoint = null;
    this.loupe.hidden = true;
    p.redraw();
    this.onChange();
  }

  /** Magnified section around the point, in the corner opposite the finger. */
  _drawLoupe(cx, cy, fingerX) {
    const p = this.player;
    const v = p.videoEl;
    if (!v.videoWidth) return;
    const dpr = window.devicePixelRatio || 1;
    const lc = this.loupe;
    const { size: LOUPE, zoom: ZOOM } = loupeSize(p.el.clientWidth);
    if (lc.width !== LOUPE * dpr) {
      lc.width = lc.height = LOUPE * dpr;
      lc.style.width = lc.style.height = `${LOUPE}px`;
    }
    lc.style.left = fingerX > p.el.clientWidth / 2 ? "10px" : "";
    lc.style.right = fingerX > p.el.clientWidth / 2 ? "" : "10px";
    lc.hidden = false;
    const ctx = lc.getContext("2d");
    const r = p.rect;
    const scale = v.videoWidth / r.w;           // CSS pixels -> video pixels
    const src = (LOUPE / ZOOM) * scale;         // size of the section in video pixels
    const sx = (cx - r.x) * scale - src / 2, sy = (cy - r.y) * scale - src / 2;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, lc.width, lc.height);
    ctx.drawImage(v, sx, sy, src, src, 0, 0, lc.width, lc.height);
    // draw the same section of the overlay canvas on top (lines and points)
    const oc = p.canvas;
    const os = oc.width / p.el.clientWidth;
    const osrc = (LOUPE / ZOOM) * os;
    ctx.drawImage(oc, cx * os - osrc / 2, cy * os - osrc / 2, osrc, osrc, 0, 0, lc.width, lc.height);
    // crosshair
    const m = lc.width / 2;
    ctx.strokeStyle = "rgba(255,255,255,.9)";
    ctx.lineWidth = dpr;
    ctx.beginPath();
    ctx.moveTo(m - 14 * dpr, m); ctx.lineTo(m - 4 * dpr, m);
    ctx.moveTo(m + 4 * dpr, m); ctx.lineTo(m + 14 * dpr, m);
    ctx.moveTo(m, m - 14 * dpr); ctx.lineTo(m, m - 4 * dpr);
    ctx.moveTo(m, m + 4 * dpr); ctx.lineTo(m, m + 14 * dpr);
    ctx.stroke();
  }

  destroy() {
    this.disable();
    this.loupe.remove();
  }
}

const clamp = (v) => Math.max(-0.2, Math.min(1.2, v));
