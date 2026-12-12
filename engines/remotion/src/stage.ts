import type { Member, Rig, Shot, Where } from "./types";

// Where a hero stands in the full frame, by `frame.where` of the plan. The camera
// (`camera.ts`) then turns, crops and scales this stage.

// `flip`: the hero walks leftwards, so it is drawn mirrored (rigs face right).
export type Spot = {
  x: number;
  y: number;
  width: number;
  height: number;
  z: number;
  flip?: boolean;
  air?: number; // px a flying hero is above its ground on its arc (T22): its shadow stays down
};

type Slot = { x: number; feet: number; scale: number; z: number };

// x and feet as shares of the frame; scale of the base hero height; z draws back to front.
const SLOTS: Record<Exclude<Where, "off_screen">, Slot> = {
  background: { x: 0.5, feet: 0.72, scale: 0.6, z: 0 },
  left: { x: 0.27, feet: 0.9, scale: 1, z: 1 },
  center: { x: 0.5, feet: 0.9, scale: 1, z: 1 },
  right: { x: 0.73, feet: 0.9, scale: 1, z: 1 },
  foreground: { x: 0.5, feet: 1.04, scale: 1.35, z: 2 },
};
const BASE_HEIGHT = 0.42; // of the frame height ...
const BASE_WIDTH = 0.4; // ... unless the hero would be wider than this share of the width
const SHARE = 0.8; // heroes in one slot stand this many box widths apart
const ARC = 0.08; // of the frame height: how far a flying hero rises half way across (T22)

// A hero crossing the frame (T14): `t` is how far along, 0 at `from`, 1 at `to`.
export type Crossing = {
  from: Exclude<Where, "off_screen">;
  to: Exclude<Where, "off_screen">;
  t: number;
  fly?: boolean; // a flying hero (T22) goes along a gentle arc, not the straight line
};

// The view of a hero crossing from one word to another (T20; `assets.view_of` is the same):
// sideways across the frame `side`, toward the viewer `front`, away from the viewer `back`.
export const viewOf = (
  from: Exclude<Where, "off_screen">,
  to: Exclude<Where, "off_screen">,
): "side" | "front" | "back" => {
  const a = SLOTS[from];
  const b = SLOTS[to];
  if (Math.abs(b.x - a.x) >= 0.05) return "side";
  return b.feet < a.feet ? "back" : "front";
};

const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;

// Slow in, slow out (the same step as `move.ts`; Node runs this file without a bundler).
const ease = (t: number): number => t * t * (3 - 2 * t);

// The slot a crossing hero stands in at `t`: x, feet and scale between the two words.
const between = (c: Crossing): Slot => {
  const a = SLOTS[c.from];
  const b = SLOTS[c.to];
  return {
    x: lerp(a.x, b.x, c.t),
    feet: lerp(a.feet, b.feet, c.t) - (c.fly ? ARC * Math.sin(Math.PI * c.t) : 0),
    scale: lerp(a.scale, b.scale, c.t),
    z: Math.max(a.z, b.z),
  };
};

export const spots = (
  members: Member[],
  rigs: Record<string, Rig>,
  width: number,
  height: number,
  crossing: Record<string, Crossing> = {},
): Map<string, Spot> => {
  const out = new Map<string, Spot>();
  const drawn = members.filter((m) => m.where !== "off_screen" && rigs[m.who]);
  const standing = drawn.filter((m) => !crossing[m.who]);
  for (const member of drawn) {
    const cross = crossing[member.who];
    const slot = cross ? between(cross) : SLOTS[member.where as keyof typeof SLOTS];
    const [vw, vh] = rigs[member.who].viewbox;
    const base = Math.min(BASE_HEIGHT * height, (BASE_WIDTH * width * vh) / vw);
    const h = base * slot.scale;
    const w = (h * vw) / vh;
    const peers = standing.filter((m) => m.where === member.where);
    const shift = cross ? 0 : (peers.indexOf(member) - (peers.length - 1) / 2) * w * SHARE;
    out.set(member.who, {
      x: slot.x * width + shift - w / 2,
      y: slot.feet * height - h,
      width: w,
      height: h,
      z: slot.z,
      ...(cross && SLOTS[cross.to].x < SLOTS[cross.from].x ? { flip: true } : {}),
      ...(cross?.fly ? { air: ARC * Math.sin(Math.PI * cross.t) * height } : {}),
    });
  }
  return out;
};

// How far along its crossing each hero of the shot is at an absolute frame: 0 at `from` until
// the act starts, an eased step over its frames, 1 at `to` after it.
const crossingsAt = (shot: Shot, frame: number, at?: number): Record<string, Crossing> => {
  const out: Record<string, Crossing> = {};
  for (const act of shot.acts ?? []) {
    if (!act.from || !act.to || out[act.who]) continue;
    const run = (frame - act.start) / Math.max(1, act.frames - 1);
    out[act.who] = {
      from: act.from,
      to: act.to,
      t: at ?? ease(Math.min(1, Math.max(0, run))),
      ...(act.move === "fly" ? { fly: true } : {}),
    };
  }
  return out;
};

// The stage of a shot: `at(frame)` where everyone stands then (what is drawn); `mid` with each
// crossing hero half way, which the camera frames; `reach` every place a crossing hero stands
// at its ends and half way (the top of a flyer's arc, T22), so the framing keeps its whole head
// on every frame of the crossing (T14).
export type Stage = {
  at: (frame: number) => Map<string, Spot>;
  mid: Map<string, Spot>;
  reach: Map<string, Spot[]>;
};

export const stageOf = (
  shot: Shot,
  rigs: Record<string, Rig>,
  width: number,
  height: number,
): Stage => {
  const build = (frame: number, t?: number) =>
    spots(shot.frame, rigs, width, height, crossingsAt(shot, frame, t));
  const mid = build(shot.start, 0.5);
  const reach = new Map<string, Spot[]>();
  for (const t of [0, 0.5, 1]) {
    for (const [who, spot] of build(shot.start, t)) reach.set(who, [...(reach.get(who) ?? []), spot]);
  }
  return { at: (frame) => build(frame), mid, reach };
};
