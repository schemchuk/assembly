import type { Spot } from "./stage";
import type { Rig, Shot } from "./types";

// The 2D camera (architecture part 6): what part of the stage a frame shows. The stage is the
// full frame with the scene and the heroes placed by `frame.where`; the camera turns, scales
// and moves over it. Every value is a pure function of the shot and the frame, so a frame
// renders the same every time (golden frames).
//
// - size: how much of the subject fills the frame height, centred on a point of it;
// - angle: `high` / `low` shift the horizon, `dutch` tilts, `over_shoulder` frames the subject
//   at a third with the other hero's near half at the edge;
// - move: offsets, zoom and turn along the shot; `truck`, `dolly`, `push_in` and `pull_out`
//   move the scene less than the heroes (parallax), `handheld` is seeded by the shot id.
// The frame never leaves the stage: the scale grows until the whole path, turned, stays on it.

export type View = {
  x: number; // stage point at the frame centre
  y: number;
  scale: number;
  rotate: number; // degrees
};

export type Camera = { scene: View; heroes: View; blur: number };

// Visible height and the point at the frame centre, in shares of the subject from its top;
// `across` is the point's share of its width. `head` is the rig's neck height (share).
type Framing = { height: number; anchor: number; across: number };

const framing = (size: string, rig: Rig | null): Framing => {
  const head = rig ? rig.neck[1] / rig.viewbox[1] : 0.4;
  switch (size) {
    case "full":
      return { height: 1.3, anchor: 0.5, across: 0.5 };
    case "medium": // waist up
      return { height: 0.85, anchor: 0.38, across: 0.5 };
    case "medium_close": // chest up
      return { height: head + 0.3, anchor: head * 0.85, across: 0.5 };
    case "close": // the head
      return { height: head * 1.25, anchor: head * 0.6, across: 0.5 };
    case "extreme_close": // eyes and mouth
      return { height: head * 0.55, anchor: head * 0.6, across: 0.5 };
    case "insert": // the front hand, where a gesture or a prop is
      return {
        height: 0.32,
        anchor: rig ? rig.front[1] / rig.viewbox[1] + 0.18 : 0.6,
        across: rig ? rig.front[0] / rig.viewbox[0] : 0.5,
      };
    default: // wide, fitted to the group in `base`
      return { height: 2.2, anchor: 0.5, across: 0.5 };
  }
};

const DUTCH = 8; // degrees
const HORIZON = 0.1; // of the view height: `high` and `low` shift the subject by this
const OTS_SUBJECT = 0.17; // over the shoulder: the subject sits this far off centre ...
const OTS_OTHER = 0.42; // ... and the other hero's centre this far on the other side
const WHIP = [0.35, 0.65]; // shares of the shot: hold, whip in between, hold on the subject
const BLUR = 0.35; // px of blur per px of whip motion per frame, at most MAX_BLUR
const MAX_BLUR = 30;

type Motion = { dx: number; dy: number; zoom: number; rot: number }; // dx, dy: view shares
const PARALLAX: Record<string, number> = { truck: 0.5, dolly: 0.5, push_in: 0.5, pull_out: 0.5 };

const smooth = (t: number) => t * t * (3 - 2 * t);
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

// FNV-1a: the handheld wobble of a shot depends on its id only.
const seed = (text: string): number => {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return (h >>> 0) / 4294967296;
};

// `side` (+1 or -1) is where the stage has more room beside the subject: a whip comes from it.
const motion = (
  move: string,
  local: number,
  frames: number,
  id: string,
  side: number,
): Motion => {
  const t = frames > 1 ? Math.min(1, Math.max(0, local / (frames - 1))) : 0;
  const still: Motion = { dx: 0, dy: 0, zoom: 1, rot: 0 };
  switch (move) {
    case "pan":
      return { ...still, dx: lerp(-0.15, 0.15, smooth(t)) };
    case "tilt": // upwards
      return { ...still, dy: lerp(0.12, -0.12, smooth(t)) };
    case "truck":
      return { ...still, dx: lerp(-0.1, 0.1, smooth(t)) };
    case "push_in":
      return { ...still, zoom: lerp(1, 1.3, smooth(t)) };
    case "pull_out":
      return { ...still, zoom: lerp(1.3, 1, smooth(t)) };
    case "zoom": // optical: linear, no parallax
      return { ...still, zoom: lerp(1, 1.4, t) };
    case "dolly": // a track: forward with a drift
      return { ...still, dx: lerp(-0.05, 0.05, smooth(t)), zoom: lerp(1, 1.15, smooth(t)) };
    case "handheld": {
      const p = seed(id) * Math.PI * 2;
      const wave = (a: number, b: number, q: number) =>
        0.6 * Math.sin(local * a + p * q) + 0.4 * Math.sin(local * b + p * (q + 1.7));
      return {
        dx: 0.012 * wave(0.37, 0.91, 1),
        dy: 0.012 * wave(0.29, 0.77, 2.3),
        zoom: 1,
        rot: 0.6 * wave(0.21, 0.53, 3.1),
      };
    }
    case "whip_pan": {
      const u = Math.min(1, Math.max(0, (t - WHIP[0]) / (WHIP[1] - WHIP[0])));
      return { ...still, dx: side * 0.9 * (1 - smooth(u)) };
    }
    default: // static
      return still;
  }
};

type Box = { x: number; y: number; width: number; height: number };

const union = (boxes: Box[]): Box => {
  const left = Math.min(...boxes.map((b) => b.x));
  const top = Math.min(...boxes.map((b) => b.y));
  const right = Math.max(...boxes.map((b) => b.x + b.width));
  const bottom = Math.max(...boxes.map((b) => b.y + b.height));
  return { x: left, y: top, width: right - left, height: bottom - top };
};

// The subject: the first speaker of the shot who is in frame, else the first hero the plan
// lists; null when no hero is drawn (the camera then frames the stage centre).
const subjectOf = (shot: Shot, placed: Map<string, Spot>): string | null => {
  const speaker = shot.lines.find((l) => l.who !== null && placed.has(l.who));
  if (speaker?.who) return speaker.who;
  return shot.frame.find((m) => placed.has(m.who))?.who ?? null;
};

type Base = { x: number; y: number; scale: number; dx: number; dy: number; rot: number };

const base = (
  shot: Shot,
  placed: Map<string, Spot>,
  rigs: Record<string, Rig>,
  width: number,
  height: number,
): Base => {
  const who = subjectOf(shot, placed);
  const still: Base = { x: width / 2, y: height / 2, scale: 1, dx: 0, dy: 0, rot: 0 };
  if (shot.size === "extreme_wide" || who === null) return angled(shot, still, null, placed, width);
  const spot = placed.get(who) as Spot;
  if (shot.size === "wide") {
    const group = union([...placed.values()]);
    const tallest = Math.max(...[...placed.values()].map((s) => s.height));
    const scale = Math.min(height / (2.2 * tallest), width / (1.15 * group.width));
    const view = { ...still, x: group.x + group.width / 2, y: group.y + group.height / 2, scale };
    return angled(shot, view, who, placed, width);
  }
  const f = framing(shot.size, rigs[who] ?? null);
  const view = {
    ...still,
    x: spot.x + f.across * spot.width,
    y: spot.y + f.anchor * spot.height,
    scale: height / (f.height * spot.height),
  };
  return angled(shot, view, who, placed, width);
};

const angled = (
  shot: Shot,
  view: Base,
  who: string | null,
  placed: Map<string, Spot>,
  width: number,
): Base => {
  switch (shot.angle) {
    case "high": // looking down: the subject sits lower
      return { ...view, dy: -HORIZON };
    case "low": // looking up: the subject sits higher
      return { ...view, dy: HORIZON };
    case "dutch":
      return { ...view, rot: DUTCH };
    case "over_shoulder": {
      if (who === null) return view;
      const subject = placed.get(who) as Spot;
      const sx = subject.x + subject.width / 2;
      const others = [...placed.entries()].filter(([id]) => id !== who).map(([, s]) => s);
      const other = others.sort(
        (a, b) => Math.abs(a.x + a.width / 2 - sx) - Math.abs(b.x + b.width / 2 - sx),
      )[0];
      if (!other) return { ...view, dx: OTS_SUBJECT };
      const ox = other.x + other.width / 2;
      const dir = ox >= sx ? 1 : -1;
      // Wide enough that the subject at a third and the other's near half both fit.
      const needed = Math.abs(ox - sx) / (OTS_SUBJECT + OTS_OTHER);
      const scale = Math.min(view.scale, width / needed);
      return { ...view, x: sx, scale, dx: dir * OTS_SUBJECT };
    }
    default:
      return view;
  }
};

export const camera = (
  shot: Shot,
  placed: Map<string, Spot>,
  rigs: Record<string, Rig>,
  width: number,
  height: number,
  local: number, // frame within the shot
): Camera => {
  const b = base(shot, placed, rigs, width, height);
  const side = b.x <= width / 2 ? 1 : -1;
  const at = (i: number) => motion(shot.move, i, shot.frames, shot.id, side);
  const path = Array.from({ length: Math.max(1, shot.frames) }, (_, i) => at(i));
  const dxs = path.map((m) => m.dx + b.dx);
  const dys = path.map((m) => m.dy + b.dy);
  const turn = Math.max(...path.map((m) => Math.abs(m.rot + b.rot)));
  const c = Math.cos((turn * Math.PI) / 180);
  const s = Math.sin((turn * Math.PI) / 180);
  const spanX = Math.max(...dxs) - Math.min(...dxs);
  const spanY = Math.max(...dys) - Math.min(...dys);
  // The smallest scale at which the turned frame and the whole path stay on the stage.
  const cover = Math.max(
    (width * c + height * s + spanX * width) / width,
    (width * s + height * c + spanY * height) / height,
  );
  const scale = Math.max(b.scale, cover, 1);
  const vw = width / scale;
  const vh = height / scale;
  const bx = (width * c + height * s) / (2 * scale);
  const by = (width * s + height * c) / (2 * scale);
  const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);
  const x0 = clamp(b.x, bx - Math.min(...dxs) * vw, width - bx - Math.max(...dxs) * vw);
  const y0 = clamp(b.y, by - Math.min(...dys) * vh, height - by - Math.max(...dys) * vh);

  const m = at(local);
  const p = PARALLAX[shot.move] ?? 1;
  const rotate = b.rot + m.rot;
  const heroes: View = {
    x: x0 + (b.dx + m.dx) * vw,
    y: y0 + (b.dy + m.dy) * vh,
    scale: scale * m.zoom,
    rotate,
  };
  const scene: View = {
    x: x0 + (b.dx + p * m.dx) * vw,
    y: y0 + (b.dy + p * m.dy) * vh,
    scale: scale * (1 + p * (m.zoom - 1)),
    rotate,
  };
  // Motion blur for the whip: screen px the image travels this frame.
  const travel = local > 0 ? Math.abs(m.dx - at(local - 1).dx) * width : 0;
  const blur = shot.move === "whip_pan" ? Math.min(MAX_BLUR, travel * BLUR) : 0;
  return { scene, heroes, blur };
};

// CSS for a W x H layer seen through a view: the view's point lands on the frame centre.
export const layerStyle = (view: View, width: number, height: number): React.CSSProperties => ({
  position: "absolute",
  left: 0,
  top: 0,
  width,
  height,
  transformOrigin: "0 0",
  transform:
    `translate(${width / 2}px, ${height / 2}px) rotate(${view.rotate}deg) ` +
    `scale(${view.scale}) translate(${-view.x}px, ${-view.y}px)`,
});
