// The resolved timeline `assembly.timing.build` writes (format 1), plus what the render adds:
// the scene image. Paths are relative to the staging dir, served as static files.

export type Line = {
  id: string;
  who: string | null;
  text: string;
  audio: string;
  start: number;
  frames: number;
  mouth: string;
};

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
  lines: Line[];
};

export type Timeline = {
  format: number;
  plan_id: string;
  width: number;
  height: number;
  fps: number;
  frames: number;
  scene: { id: string; image: string } | null;
  shots: Shot[];
};
