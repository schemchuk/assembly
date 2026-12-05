import type { Member, Rig, Where } from "./types";

// Where a hero stands in the full frame, by `frame.where` of the plan. The camera (T08)
// crops and scales this stage; here every shot is seen whole.

export type Spot = { x: number; y: number; width: number; height: number; z: number };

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

export const spots = (
  members: Member[],
  rigs: Record<string, Rig>,
  width: number,
  height: number,
): Map<string, Spot> => {
  const out = new Map<string, Spot>();
  const drawn = members.filter((m) => m.where !== "off_screen" && rigs[m.who]);
  for (const member of drawn) {
    const slot = SLOTS[member.where as keyof typeof SLOTS];
    const [vw, vh] = rigs[member.who].viewbox;
    const base = Math.min(BASE_HEIGHT * height, (BASE_WIDTH * width * vh) / vw);
    const h = base * slot.scale;
    const w = (h * vw) / vh;
    const peers = drawn.filter((m) => m.where === member.where);
    const shift = (peers.indexOf(member) - (peers.length - 1) / 2) * w * SHARE;
    out.set(member.who, {
      x: slot.x * width + shift - w / 2,
      y: slot.feet * height - h,
      width: w,
      height: h,
      z: slot.z,
    });
  }
  return out;
};
