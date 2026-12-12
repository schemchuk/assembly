import type { Act, Movement, Rig, Shot } from "./types";

// The movement interpreter (assets/v1.5, ADR 014): a movement is data, a few phases the
// render blends one into the next. A pure function of the frame, so every render of a frame
// is the same. A looping movement blends its last phase into its first, so frame `cycle`
// equals frame 0 and the loop closes.

export type Turns = {
  turns: Record<string, number>; // part id -> degrees around its pivot
  lift: number; // viewBox units the whole figure goes up
  sway: number; // degrees the whole figure leans around its feet
  turn: number; // -1..1, the head looks to the left / right: it narrows and shifts (T16)
};

const WHOLE = ["lift", "sway", "turn"];

// Slow in, slow out between two phases.
const ease = (t: number): number => t * t * (3 - 2 * t);

// The movement a hero plays at this frame (absolute), if any: the first act that covers it.
export const actAt = (shot: Shot, who: string, frame: number): Act | null =>
  (shot.acts ?? []).find((a) => a.who === who && frame >= a.start && frame < a.start + a.frames) ??
  null;

export const turnsAt = (move: Movement, frames: number): Turns => {
  const n = move.phases.length;
  const looping = move.loop !== false;
  // Position along the phases: 0 is the first, 1 the second; a loop's `n` is the first again.
  const at = looping
    ? ((frames % move.cycle) / move.cycle) * n
    : Math.min(frames / move.cycle, 1) * (n - 1);
  const from = Math.min(Math.floor(at), n - 1);
  const to = looping ? (from + 1) % n : Math.min(from + 1, n - 1);
  const k = ease(at - from);
  const a = move.phases[from];
  const b = move.phases[to];
  const mix = (key: string): number => (a[key] ?? 0) + ((b[key] ?? 0) - (a[key] ?? 0)) * k;
  const turns: Record<string, number> = {};
  for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
    if (!WHOLE.includes(key)) turns[key] = mix(key);
  }
  return { turns, lift: mix("lift"), sway: mix("sway"), turn: mix("turn") };
};

// A part with its own movement (T17, `rig.points[part].own`) plays it all the time, standing or
// walking, besides what the hero's movement does with it. The shot's own frame drives it.
export const withOwn = (
  base: Turns | null,
  rig: Rig,
  moves: Record<string, Movement> | undefined,
  frame: number,
): Turns | null => {
  let out = base;
  for (const [id, joints] of Object.entries(rig.points ?? {})) {
    const movement = joints.own ? moves?.[joints.own] : undefined;
    if (!movement) continue;
    const add = turnsAt(movement, frame).turns[id] ?? 0;
    out = out ?? { turns: {}, lift: 0, sway: 0, turn: 0 };
    out = { ...out, turns: { ...out.turns, [id]: (out.turns[id] ?? 0) + add } };
  }
  return out;
};

// A flying hero (T22): it lists the movement `fly` and has no `leg*` parts. Standing it hovers:
// it plays `fly` all the time (a bob of the whole hero as `lift` phases, the consumer's
// numbers), from a frame offset seeded by its id, so two flyers never bob together.
export const FLY = "fly";

export const flies = (hero: { parts?: string[]; moves?: Record<string, Movement> }): boolean =>
  Boolean(hero.moves?.[FLY]) && !(hero.parts ?? []).some((p) => p.startsWith("leg"));

// A small, stable hash of the hero id: the same id gives the same offset on every render.
export const seedOf = (id: string): number => {
  let h = 7;
  for (const c of id) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return h;
};

export const hoverAt = (move: Movement, who: string, frame: number): Turns =>
  turnsAt(move, frame + (seedOf(who) % move.cycle));
