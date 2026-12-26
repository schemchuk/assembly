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
// No head is cut by the frame edge (issue #11): the subject keeps headroom above the top of
// its box for the whole shot (bar `extreme_close` and `insert`, which crop the head by
// design), and another hero whose head would not be whole in frame at some point of the
// shot is left out of it; the over-the-shoulder hero is kept, the edge is its point.
// Captions never cover a face: with captions at the top (`clear`, the share of the frame they
// can take) every head drawn sits below them. The camera looks higher, steps back when the
// head would not fit under them (`extreme_close` and `insert` too, if the head shows at all),
// and frames `full` a little wider so the feet stay.

export type View = {
  x: number; // stage point at the frame centre
  y: number;
  scale: number;
  rotate: number; // degrees
};

// `hidden`: heroes left out of the shot, their heads would be cut by the frame edge.
// `layer(depth)`: the view of a scene layer at a depth (0 at the camera, 1 at the horizon).
export type Camera = {
  scene: View;
  heroes: View;
  layer: (depth: number) => View;
  blur: number;
  hidden: Set<string>;
};

// Visible height and the point at the frame centre, in shares of the subject from its top;
// `across` is the point's share of its width. `head` is the rig's neck height (share).
type Framing = { height: number; anchor: number; across: number };

const framing = (size: string, rig: Rig | null, clear: number): Framing => {
  const head = rig ? rig.neck[1] / rig.viewbox[1] : 0.4;
  switch (size) {
    case "full":
      return { height: Math.max(1.3, FULL_ROOM / (1 - clear)), anchor: 0.5, across: 0.5 };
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
const FULL_ROOM = 1.03; // `full` under captions: the hero and a little, in the room left
const HORIZON = 0.1; // of the view height: `high` and `low` shift the subject by this
const OTS_SUBJECT = 0.17; // over the shoulder: the subject sits this far off centre ...
const OTS_OTHER = 0.42; // ... and the other hero's centre this far on the other side
const WHIP = [0.35, 0.65]; // shares of the shot: hold, whip in between, hold on the subject
const BLUR = 0.35; // px of blur per px of whip motion per frame, at most MAX_BLUR
const MAX_BLUR = 30;
const HEADROOM = 0.03; // of the frame height, kept above the top of the subject's box
const HEAD_WIDTH = 0.7; // of the head's height: the face with its ears, a hat brim
const CHIN = 0.12; // of the head's height: a mouth or a muzzle reaches below the neck
const CROPS_HEAD = new Set(["extreme_close", "insert"]);

type Motion = { dx: number; dy: number; zoom: number; rot: number }; // dx, dy: view shares
const PARALLAX: Record<string, number> = { truck: 0.5, dolly: 0.5, push_in: 0.5, pull_out: 0.5 };
const PARALLAX_DEFAULT = 0.5; // profile `parallax`: equals the flat scene's share above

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

// Every place a hero stands in the shot (a crossing hero has its two ends), by hero id.
type Reach = Map<string, Spot[]>;
const placesOf = (id: string, placed: Map<string, Spot>, reach?: Reach): Spot[] =>
  reach?.get(id) ?? [placed.get(id) as Spot];

type Base = { x: number; y: number; scale: number; dx: number; dy: number; rot: number };

// The head of a hero in stage px: from the top of its box down to the neck, the rig's
// `head_width` (else HEAD_WIDTH of its height) wide around the neck. The box top lies at or
// above the top of the hat.
const headOf = (spot: Spot, rig: Rig | undefined): Box => {
  const [vw, vh] = rig ? rig.viewbox : [1, 1];
  const [nx, ny] = rig ? rig.neck : [0.5, 0.4];
  const high = (ny / vh) * spot.height;
  const wide = rig?.head_width ? (rig.head_width / vw) * spot.width : high * HEAD_WIDTH;
  const cx = spot.x + ((spot.flip ? vw - nx : nx) / vw) * spot.width;
  return { x: cx - wide / 2, y: spot.y, width: wide, height: high };
};

// Where a stage point lands in the frame through a view (as `layerStyle` draws it).
const onFrame = (view: View, x: number, y: number, width: number, height: number) => {
  const r = (view.rotate * Math.PI) / 180;
  const ux = (x - view.x) * view.scale;
  const uy = (y - view.y) * view.scale;
  return {
    x: width / 2 + ux * Math.cos(r) - uy * Math.sin(r),
    y: height / 2 + ux * Math.sin(r) + uy * Math.cos(r),
  };
};

// The head with room under it: a camera that moved it down keeps the mouth in frame.
const withChin = (head: Box, clear: number): Box =>
  clear > 0 ? { ...head, height: head.height * (1 + CHIN) } : head;

const EDGE = 0.5; // px of slack, so a head that just touches the edge still counts as whole
const whole = (box: Box, view: View, width: number, height: number): boolean =>
  [
    [box.x, box.y],
    [box.x + box.width, box.y],
    [box.x, box.y + box.height],
    [box.x + box.width, box.y + box.height],
  ].every(([x, y]) => {
    const p = onFrame(view, x, y, width, height);
    return p.x >= -EDGE && p.x <= width + EDGE && p.y >= -EDGE && p.y <= height + EDGE;
  });

// Whether no part of the box lies under the captions: it is below them, or out of the frame.
const uncovered = (box: Box, view: View, width: number, height: number, clear: number): boolean => {
  if (clear <= 0) return true;
  const corners = [
    onFrame(view, box.x, box.y, width, height),
    onFrame(view, box.x + box.width, box.y, width, height),
    onFrame(view, box.x, box.y + box.height, width, height),
    onFrame(view, box.x + box.width, box.y + box.height, width, height),
  ];
  const xs = corners.map((p) => p.x);
  const ys = corners.map((p) => p.y);
  if (Math.max(...xs) <= 0 || Math.min(...xs) >= width || Math.max(...ys) <= 0) return true;
  return Math.min(...ys) >= clear * height - EDGE;
};

// The hero the over-the-shoulder angle puts at the frame edge: the one nearest the subject.
const shoulderOf = (who: string, placed: Map<string, Spot>): string | null => {
  const subject = placed.get(who) as Spot;
  const sx = subject.x + subject.width / 2;
  const others = [...placed.entries()].filter(([id]) => id !== who);
  const dist = ([, s]: [string, Spot]) => Math.abs(s.x + s.width / 2 - sx);
  return others.sort((a, b) => dist(a) - dist(b))[0]?.[0] ?? null;
};

const base = (
  shot: Shot,
  placed: Map<string, Spot>,
  rigs: Record<string, Rig>,
  width: number,
  height: number,
  clear: number,
  reach?: Reach,
): Base => {
  const who = subjectOf(shot, placed);
  const still: Base = { x: width / 2, y: height / 2, scale: 1, dx: 0, dy: 0, rot: 0 };
  if (shot.size === "extreme_wide" || who === null) return angled(shot, still, null, placed, width);
  const spot = placed.get(who) as Spot;
  if (shot.size === "wide") {
    const group = union(reach ? [...reach.values()].flat() : [...placed.values()]);
    const tallest = Math.max(...[...placed.values()].map((s) => s.height));
    const scale = Math.min(height / (2.2 * tallest), width / (1.15 * group.width));
    const view = { ...still, x: group.x + group.width / 2, y: group.y + group.height / 2, scale };
    return angled(shot, view, who, placed, width);
  }
  const f = framing(shot.size, rigs[who] ?? null, clear);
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
      const near = shoulderOf(who, placed);
      if (near === null) return { ...view, dx: OTS_SUBJECT };
      const other = placed.get(near) as Spot;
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
  parallax = PARALLAX_DEFAULT, // the profile's number: how far the far layer lags the heroes
  reach?: Reach, // a crossing hero's ends (stage.ts `stageOf`): its head stays whole at both
  clear = 0, // the share of the frame the captions take from the top (captions.ts `clearOf`)
): Camera => {
  const b = base(shot, placed, rigs, width, height, clear, reach);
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
  const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);
  const who = subjectOf(shot, placed);
  // Heads are judged on the frames the shot rests on: a whip only once it lands.
  const judged = shot.move === "whip_pan" ? path.slice(Math.ceil(WHIP[1] * (path.length - 1))) : path;

  // The frame for a scale: where its centre goes, the subject's headroom kept.
  const fit = (scale: number, keepsHead: boolean) => {
    const vw = width / scale;
    const vh = height / scale;
    const bx = (width * c + height * s) / (2 * scale);
    const by = (width * s + height * c) / (2 * scale);
    const x0 = clamp(b.x, bx - Math.min(...dxs) * vw, width - bx - Math.max(...dxs) * vw);
    const yMax = height - by - Math.max(...dys) * vh;
    const yMin = by - Math.min(...dys) * vh;
    // Headroom: the view rises until the subject's box top sits HEADROOM below the frame
    // top on every frame, zoom included, or below the captions with every other hero's; the
    // stage edge still wins.
    let y1 = yMax;
    if (keepsHead) {
      const ids = clear > 0 ? [...placed.keys()] : [who as string];
      const top = Math.min(...ids.flatMap((id) => placesOf(id, placed, reach).map((p) => p.y)));
      const room = Math.max(HEADROOM, clear);
      for (const m of path) {
        y1 = Math.min(y1, top - (b.dy + m.dy) * vh + ((0.5 - room) * height) / (scale * m.zoom));
      }
    }
    const y0 = clamp(Math.min(b.y, y1), yMin, yMax);
    const heroesAt = (m: Motion): View => ({
      x: x0 + (b.dx + m.dx) * vw,
      y: y0 + (b.dy + m.dy) * vh,
      scale: scale * m.zoom,
      rotate: b.rot + m.rot,
    });
    return { scale, vw, vh, x0, y0, heroesAt };
  };

  // The smallest scale at which the turned frame and the whole path stay on the stage.
  const floor = Math.max(cover, 1);
  const start = Math.max(b.scale, floor);
  const heads =
    who === null ? [] : placesOf(who, placed, reach).map((p) => headOf(p, rigs[who]));
  // A shot that crops the head by design keeps it whole only when it would sit under captions.
  let keepsHead = who !== null && !CROPS_HEAD.has(shot.size);
  let f = fit(start, keepsHead);
  const under = (m: Motion) =>
    !heads.every((head) => uncovered(head, f.heroesAt(m), width, height, clear));
  if (who !== null && !keepsHead && judged.some(under)) {
    keepsHead = true;
    f = fit(start, keepsHead);
  }
  // The camera steps back until the subject's whole head stays in frame, below the captions
  // (a push-in on a close shot would otherwise end inside the hat), never past the stage edge.
  if (keepsHead) {
    const seen = (m: Motion) =>
      !under(m) && heads.every((head) => whole(withChin(head, clear), f.heroesAt(m), width, height));
    while (f.scale > floor && !judged.every(seen)) {
      f = fit(Math.max(floor, f.scale * 0.97), keepsHead);
    }
  }
  const { scale, vw, vh, x0, y0, heroesAt } = f;

  const keep = new Set(who === null ? [] : [who]);
  const near = who !== null && shot.angle === "over_shoulder" ? shoulderOf(who, placed) : null;
  if (near !== null) keep.add(near);
  const hidden = new Set(
    [...placed.entries()]
      .filter(([id, spot]) => {
        if (keep.has(id)) return false;
        const heads = placesOf(id, placed, reach).map((p) => headOf(p, rigs[id]));
        return !judged.every((m) =>
          heads.every(
            (head) =>
              whole(head, heroesAt(m), width, height) &&
              uncovered(head, heroesAt(m), width, height, clear),
          ),
        );
      })
      .map(([id]) => id),
  );

  const m = at(local);
  const p = PARALLAX[shot.move] ?? 1;
  const rotate = b.rot + m.rot;
  const heroes = heroesAt(m);
  const through = (q: number): View => ({
    x: x0 + (b.dx + q * m.dx) * vw,
    y: y0 + (b.dy + q * m.dy) * vh,
    scale: scale * (1 + q * (m.zoom - 1)),
    rotate,
  });
  const scene = through(p);
  // A layer moves with the heroes less by `parallax * depth`, on the moves that part the
  // scene from the heroes; on the others (pan, tilt, handheld ...) every layer moves with them.
  const layer = (depth: number) => through(shot.move in PARALLAX ? 1 - parallax * depth : 1);
  // Motion blur for the whip: screen px the image travels this frame.
  const travel = local > 0 ? Math.abs(m.dx - at(local - 1).dx) * width : 0;
  const blur = shot.move === "whip_pan" ? Math.min(MAX_BLUR, travel * BLUR) : 0;
  return { scene, heroes, layer, blur, hidden };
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

// The heroes drawn in a shot whose head the frame edge cuts on some frame it rests on, with
// the first such frame: what issue #11 forbids, bar the cuts the shot means (`extreme_close`
// and `insert` on the subject, the over-the-shoulder hero). Tests run it under Node.
export const cutHeads = (
  shot: Shot,
  placed: Map<string, Spot>,
  rigs: Record<string, Rig>,
  width: number,
  height: number,
  reach?: Reach,
  clear = 0,
): { who: string; frame: number }[] => {
  const who = subjectOf(shot, placed);
  const allowed = new Set<string>();
  if (who !== null && CROPS_HEAD.has(shot.size)) allowed.add(who);
  if (who !== null && shot.angle === "over_shoulder") {
    const near = shoulderOf(who, placed);
    if (near !== null) allowed.add(near);
  }
  const frames = Math.max(1, shot.frames);
  const first = shot.move === "whip_pan" ? Math.ceil(WHIP[1] * (frames - 1)) : 0;
  const out: { who: string; frame: number }[] = [];
  const views = Array.from({ length: frames - first }, (_, i) =>
    camera(shot, placed, rigs, width, height, first + i, undefined, reach, clear),
  );
  for (const id of placed.keys()) {
    if (allowed.has(id) || views[0].hidden.has(id)) continue;
    const heads = placesOf(id, placed, reach).map((p) => headOf(p, rigs[id]));
    const bad = views.findIndex((v) => !heads.every((head) => whole(head, v.heroes, width, height)));
    if (bad >= 0) out.push({ who: id, frame: first + bad });
  }
  return out;
};

// The heroes drawn in a shot with a part of the head under the captions on some frame it
// rests on, with the first such frame: none is allowed. Tests run it under Node.
export const coveredHeads = (
  shot: Shot,
  placed: Map<string, Spot>,
  rigs: Record<string, Rig>,
  width: number,
  height: number,
  clear: number,
  reach?: Reach,
): { who: string; frame: number }[] => {
  const frames = Math.max(1, shot.frames);
  const first = shot.move === "whip_pan" ? Math.ceil(WHIP[1] * (frames - 1)) : 0;
  const views = Array.from({ length: frames - first }, (_, i) =>
    camera(shot, placed, rigs, width, height, first + i, undefined, reach, clear),
  );
  const out: { who: string; frame: number }[] = [];
  for (const id of placed.keys()) {
    if (views[0].hidden.has(id)) continue;
    const heads = placesOf(id, placed, reach).map((p) => headOf(p, rigs[id]));
    const bad = views.findIndex(
      (v) => !heads.every((head) => uncovered(head, v.heroes, width, height, clear)),
    );
    if (bad >= 0) out.push({ who: id, frame: first + bad });
  }
  return out;
};
