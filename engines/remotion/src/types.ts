// The resolved timeline `assembly.timing.build` writes (format 1), plus what the render adds:
// the scene image and the heroes in frame. Paths are relative to the staging dir, served as
// static files.

export type Mouth = 0 | 1 | 2;

export type Line = {
  id: string;
  who: string | null;
  text: string;
  audio: string;
  pose: string;
  start: number;
  frames: number;
  mouth: string; // one digit per frame of the line: 0 closed, 1 open, 2 wide
};

export type Where = "left" | "center" | "right" | "foreground" | "background" | "off_screen";

export type Member = { who: string; where: Where };

export type Shot = {
  id: string;
  beat_id: string;
  start: number;
  frames: number;
  planned_frames: number;
  size: string;
  angle: string;
  move: string;
  transition: string;
  frame: Member[];
  acts?: Act[];
  scene?: Scene; // the scene of the shot's `place` (T21), else the timeline's
  action: string;
  lines: Line[];
  in: Join; // how the shot comes in: the previous shot's transition
  out: Join; // how it passes into the next
};

// A transition on one side of a cut: the frames it takes there (0 for a cut).
export type Join = { kind: string; frames: number };

// A line's own text, verbatim; `words` (frames from the line's start) when word by word.
export type Caption = {
  line_id: string;
  start: number;
  frames: number;
  text: string;
  words?: { text: string; start: number }[];
};

export type Cue = { kind: "voice" | "sound"; id: string; audio: string; start: number };

// The music bed: from `start` for `frames` frames, one linear gain per frame (ducking and
// fades are computed from the timeline by assembly, never here).
export type Bed = { id: string; audio: string; start: number; frames: number; gains: number[] };

export type Point = [number, number];

export type Rig = {
  viewbox: Point;
  neck: Point;
  front: Point;
  back: Point;
  blink?: number;
  holds?: boolean;
  head_width?: number; // viewBox units, centred on the neck
  // per part: `pivot`, `knee`, ..., `parent`, the part whose turn this one follows (a shin, a held
  // prop) and `own`, the looped movement this part plays all the time, standing or walking (a tail)
  points?: Record<
    string,
    { pivot?: Point; knee?: Point; parent?: string; own?: string; [joint: string]: Point | string | undefined }
  >;
};

// A movement as data (assets/v1.5): phases of turns by part id (degrees), `lift`, `sway`.
export type Movement = {
  cycle: number; // frames for one pass through the phases
  loop?: boolean; // default true; false plays once and holds the last phase
  phases: Record<string, number>[];
};

// A hero plays a movement over these absolute frames of a shot. With `from` and `to` (plan
// `where` words) it crosses the frame over them: it stands at `from` before, at `to` after.
export type Act = {
  who: string;
  move: string;
  start: number;
  frames: number;
  from?: Exclude<Where, "off_screen">;
  to?: Exclude<Where, "off_screen">;
};

// Another view of a hero (assets/v1.5, T20): its own art, rig and movements.
export type View = { svg: string; rig: Rig; parts?: string[]; moves?: Record<string, Movement> };

export type HeroAsset = {
  svg: string;
  rig: Rig;
  poses: string[];
  parts?: string[];
  moves?: Record<string, Movement>;
  facing?: "front"; // the art looks at the viewer: a crossing shows the view its direction needs
  views?: { side?: View; back?: View };
};

export type Scene = { id: string; image: string; layers?: { image: string; depth: number }[] };

export type Timeline = {
  format: number;
  plan_id: string;
  width: number;
  height: number;
  fps: number;
  frames: number;
  scene: Scene | null;
  heroes: Record<string, HeroAsset>;
  shots: Shot[];
  captions: Caption[];
  captions_at: "top" | "bottom";
  parallax: number;
  audio: Cue[];
  music?: Bed;
};
