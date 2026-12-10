import { Composition } from "remotion";
import { Reel, reelMetadata } from "./Reel";
import type { Timeline } from "./types";

// One composition for every plan: the plan is data (the timeline passed with --props), never
// new code. The default props are an empty sample for the studio.
const SAMPLE: Timeline = {
  format: 1,
  plan_id: "studio",
  width: 1080,
  height: 1920,
  fps: 30,
  frames: 60,
  scene: null,
  heroes: {},
  shots: [],
  captions: [],
  captions_at: "top",
  parallax: 0.5,
  audio: [],
};

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Reel"
    component={Reel}
    durationInFrames={SAMPLE.frames}
    fps={SAMPLE.fps}
    width={SAMPLE.width}
    height={SAMPLE.height}
    calculateMetadata={reelMetadata}
    defaultProps={SAMPLE}
  />
);
