import type { CalculateMetadataFunction } from "remotion";
import { AbsoluteFill, Img, Sequence, staticFile } from "remotion";
import type { Shot, Timeline } from "./types";

// Size, fps and length come from the timeline, so the video matches what timing resolved.
export const reelMetadata: CalculateMetadataFunction<Timeline> = ({ props }) => ({
  durationInFrames: Math.max(1, props.frames),
  fps: props.fps,
  width: props.width,
  height: props.height,
});

// T06: the scene per shot and plain cuts. Heroes (T07), camera (T08), transitions,
// captions and sound (T09) are drawn by their own components later.
const ShotView: React.FC<{ shot: Shot; scene: Timeline["scene"] }> = ({ scene }) => (
  <AbsoluteFill style={{ backgroundColor: "#000" }}>
    {scene ? (
      <Img
        src={staticFile(scene.image)}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
      />
    ) : null}
  </AbsoluteFill>
);

export const Reel: React.FC<Timeline> = ({ shots, scene }) => (
  <AbsoluteFill style={{ backgroundColor: "#000" }}>
    {shots.map((shot) => (
      <Sequence key={shot.id} from={shot.start} durationInFrames={shot.frames} name={shot.id}>
        <ShotView shot={shot} scene={scene} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
