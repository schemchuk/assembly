import type { Line, Mouth, Rig } from "./types";

// A hero's pose at one frame: part switches and turns. A pure function of the frame, so
// every render of a frame is the same (golden frames rely on it).

export type Pose = {
  mouth: Mouth;
  eyesClosed: boolean;
  head: number; // degrees around the neck
  front: number; // arm-front, degrees around its shoulder (negative raises it)
  back: number; // arm-back, degrees around its shoulder (positive raises it)
  lift: number; // viewBox units the whole figure goes up
};

const BLINK_EVERY = 96; // frames between blinks
const BLINK_FOR = 4; // frames the eyes stay shut

// The line the hero speaks at this frame (absolute frames), if any.
export const speaking = (who: string, lines: Line[], frame: number): Line | null =>
  lines.find((l) => l.who === who && frame >= l.start && frame < l.start + l.frames) ?? null;

const mouthAt = (line: Line, frame: number): Mouth => {
  const digit = Number(line.mouth[frame - line.start] ?? "0");
  return (digit === 1 || digit === 2 ? digit : 0) as Mouth;
};

export const poseOf = (rig: Rig, line: Line | null, frame: number): Pose => {
  const blink = (frame + (rig.blink ?? 0)) % BLINK_EVERY < BLINK_FOR;
  const rest: Pose = {
    mouth: 0,
    eyesClosed: blink,
    head: Math.sin(frame / 22) * 1.5,
    front: 0,
    back: 0,
    lift: 0,
  };
  if (!line) return rest;
  const mouth = mouthAt(line, frame);
  const back = (deg: number) => (rig.holds ? 0 : deg); // a hand holding a prop stays put
  const nod = Math.sin(frame / 5) * 3;
  switch (line.pose) {
    case "idle": // speaks without gestures
      return { ...rest, mouth };
    case "point":
      return { ...rest, mouth, head: -4 + nod / 2, front: -112 + Math.sin(frame / 6) * 4 };
    case "shrug":
      return { ...rest, mouth, head: 8 + nod / 2, front: -52, back: back(52), lift: 4 };
    case "laugh":
      return {
        ...rest,
        mouth: mouth === 0 ? 1 : 2,
        eyesClosed: true,
        head: Math.sin(frame / 2) * 6,
        front: -18 + Math.sin(frame / 3) * 10,
        back: back(14),
        lift: Math.abs(Math.sin(frame / 3)) * 6,
      };
    default: // talking
      return { ...rest, mouth, head: nod, front: -8 + Math.sin(frame / 7) * 8 };
  }
};
