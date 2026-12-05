import type { CalculateMetadataFunction } from "remotion";
import { AbsoluteFill, Img, Sequence, staticFile, useCurrentFrame } from "remotion";
import { camera, layerStyle } from "./camera";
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

// T06 drew the scene per shot and plain cuts, T07 the heroes on it, T08 the camera over both.
// Transitions, captions and sound (T09) are drawn by their own components later.
const ShotView: React.FC<{ shot: Shot; timeline: Timeline }> = ({ shot, timeline }) => {
  const local = useCurrentFrame();
  const frame = shot.start + local; // absolute: blinks and sways run on across cuts
  const { scene, heroes, width, height } = timeline;
  const rigs = Object.fromEntries(Object.entries(heroes).map(([id, h]) => [id, h.rig]));
  const placed = spots(shot.frame, rigs, width, height);
  const order = [...placed.entries()].sort((a, b) => a[1].z - b[1].z);
  const view = camera(shot, placed, rigs, width, height, local);
  return (
    // The blur sits inside the clip, so it smears the stage beyond the edge, not black.
    <AbsoluteFill style={{ backgroundColor: "#000", overflow: "hidden" }}>
      <AbsoluteFill
        style={{ filter: view.blur > 0 ? `blur(${view.blur.toFixed(2)}px)` : undefined }}
      >
        <div style={layerStyle(view.scene, width, height)}>
          {scene ? (
            <Img
              src={staticFile(scene.image)}
              style={{ width: "100%", height: "100%", objectFit: "cover" }}
            />
          ) : null}
        </div>
        <div style={layerStyle(view.heroes, width, height)}>
          {order.map(([who, spot]) => (
            <Hero
              key={who}
              svg={heroes[who].svg}
              rig={heroes[who].rig}
              pose={poseOf(heroes[who].rig, speaking(who, shot.lines, frame), frame)}
              style={{ left: spot.x, top: spot.y, width: spot.width, height: spot.height }}
            />
          ))}
        </div>
      </AbsoluteFill>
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
