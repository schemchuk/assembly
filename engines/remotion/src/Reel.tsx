import type { CalculateMetadataFunction } from "remotion";
import { AbsoluteFill, Img, Sequence, staticFile, useCurrentFrame } from "remotion";
import { Hero } from "./Hero";
import { poseOf, speaking } from "./pose";
import { spots } from "./stage";
import type { Shot, Timeline } from "./types";

// Size, fps and length come from the timeline, so the video matches what timing resolved.
export const reelMetadata: CalculateMetadataFunction<Timeline> = ({ props }) => ({
  durationInFrames: Math.max(1, props.frames),
  fps: props.fps,
  width: props.width,
  height: props.height,
});

// T06 drew the scene per shot and plain cuts; T07 the heroes on it. Camera (T08),
// transitions, captions and sound (T09) are drawn by their own components later.
const ShotView: React.FC<{ shot: Shot; timeline: Timeline }> = ({ shot, timeline }) => {
  const frame = shot.start + useCurrentFrame(); // absolute: blinks and sways run on across cuts
  const { scene, heroes, width, height } = timeline;
  const rigs = Object.fromEntries(Object.entries(heroes).map(([id, h]) => [id, h.rig]));
  const placed = spots(shot.frame, rigs, width, height);
  const order = [...placed.entries()].sort((a, b) => a[1].z - b[1].z);
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {scene ? (
        <Img
          src={staticFile(scene.image)}
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
      ) : null}
      {order.map(([who, spot]) => (
        <Hero
          key={who}
          svg={heroes[who].svg}
          rig={heroes[who].rig}
          pose={poseOf(heroes[who].rig, speaking(who, shot.lines, frame), frame)}
          style={{ left: spot.x, top: spot.y, width: spot.width, height: spot.height }}
        />
      ))}
    </AbsoluteFill>
  );
};

export const Reel: React.FC<Timeline> = (timeline) => (
  <AbsoluteFill style={{ backgroundColor: "#000" }}>
    {timeline.shots.map((shot) => (
      <Sequence key={shot.id} from={shot.start} durationInFrames={shot.frames} name={shot.id}>
        <ShotView shot={shot} timeline={timeline} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
