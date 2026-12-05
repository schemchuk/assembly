import type { Shot } from "./types";

// How a shot looks at the joins (T09), a pure function of its frame. The timeline gives
// each side of a cut its frames (`assembly.timing.join`): `dissolve` and `whip` overlap the
// two shots in a window centred on the cut, so the outgoing shot is drawn on past its end
// and the incoming one from before its start; `fade` goes to black and back inside each
// shot. Cuts take no frames.

const OVERLAP = new Set(["dissolve", "whip"]);

export type Look = { opacity: number; x: number; blur: number; black: number };

// Frames drawn before the shot's start and after its end.
export const span = (shot: Shot): { lead: number; trail: number } => ({
  lead: OVERLAP.has(shot.in.kind) ? shot.in.frames : 0,
  trail: OVERLAP.has(shot.out.kind) ? shot.out.frames : 0,
});

const clamp = (v: number) => Math.min(1, Math.max(0, v));
const ease = (t: number) => t * t * (3 - 2 * t); // smoothstep: starts and lands softly

// Progress 0..1 through a window of 2*half frames centred on frame `cut` of the shot.
const through = (local: number, cut: number, half: number) =>
  clamp((local - (cut - half) + 0.5) / (2 * half));

const WHIP_BLUR = 0.04; // of the width, at the whip's fastest

export const look = (shot: Shot, local: number, width: number): Look => {
  const out: Look = { opacity: 1, x: 0, blur: 0, black: 0 };
  const { in: enter, out: leave, frames } = shot;
  if (enter.frames > 0) {
    const p = through(local, 0, enter.frames);
    if (enter.kind === "dissolve") out.opacity = ease(p);
    if (enter.kind === "whip") {
      out.x = (1 - ease(p)) * width; // comes in from the right ...
      out.blur = Math.sin(Math.PI * p) * WHIP_BLUR * width;
    }
    if (enter.kind === "fade") out.black = Math.max(out.black, 1 - clamp(local / enter.frames));
  }
  if (leave.frames > 0) {
    const p = through(local, frames, leave.frames);
    if (leave.kind === "whip") {
      out.x = -ease(p) * width; // ... as the outgoing one leaves to the left
      out.blur = Math.max(out.blur, Math.sin(Math.PI * p) * WHIP_BLUR * width);
    }
    if (leave.kind === "fade") {
      out.black = Math.max(out.black, clamp((local - (frames - leave.frames) + 1) / leave.frames));
    }
  }
  return out;
};
