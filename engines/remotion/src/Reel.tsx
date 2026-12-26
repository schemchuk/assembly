import type { CalculateMetadataFunction } from "remotion";
import {
  AbsoluteFill,
  Html5Audio,
  Img,
  Sequence,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { camera, layerStyle } from "./camera";
import { CaptionView } from "./Caption";
import { clearOf } from "./captions";
import { Hero } from "./Hero";
import { actAt, FLY, flies, hoverAt, turnsAt, withOwn } from "./move";
import { poseOf, speaking } from "./pose";
import { stageOf, viewOf } from "./stage";
import { look, span } from "./transition";
import type { Shot, Timeline } from "./types";

// Size, fps and length come from the timeline, so the video matches what timing resolved.
export const reelMetadata: CalculateMetadataFunction<Timeline> = ({ props }) => ({
  durationInFrames: Math.max(1, props.frames),
  fps: props.fps,
  width: props.width,
  height: props.height,
});

// T06 drew the scene per shot and plain cuts, T07 the heroes on it, T08 the camera over both,
// T09 the joins (`transition.ts`), the captions over the picture and the audio track.
const ShotView: React.FC<{ shot: Shot; timeline: Timeline }> = ({ shot, timeline }) => {
  const local = useCurrentFrame() - span(shot).lead; // negative while it comes in early
  const frame = shot.start + local; // absolute: blinks and sways run on across cuts
  const { heroes, width, height, parallax } = timeline;
  const scene = shot.scene ?? timeline.scene; // a shot with a place has its own (T21)
  const rigs = Object.fromEntries(Object.entries(heroes).map(([id, h]) => [id, h.rig]));
  const stage = stageOf(shot, rigs, width, height);
  const placed = stage.at(frame); // where each hero stands now: a crossing hero is on its way
  // The camera frames the stage with a crossing hero half way, its head whole at both ends.
  const clear = clearOf(timeline.captions, timeline.captions_at, width, height);
  const view = camera(shot, stage.mid, rigs, width, height, local, parallax, stage.reach, clear);
  const order = [...placed.entries()]
    .filter(([who]) => !view.hidden.has(who))
    .sort((a, b) => a[1].z - b[1].z);
  const join = look(shot, local, width);
  const blur = view.blur + join.blur;
  return (
    // The blur sits inside the clip, so it smears the stage beyond the edge, not black.
    <AbsoluteFill
      style={{
        backgroundColor: "#000",
        overflow: "hidden",
        opacity: join.opacity,
        transform: join.x ? `translateX(${join.x.toFixed(2)}px)` : undefined,
      }}
    >
      <AbsoluteFill style={{ filter: blur > 0 ? `blur(${blur.toFixed(2)}px)` : undefined }}>
        {scene?.layers?.length ? (
          // Far to near; each layer has the whole canvas and its own view (parallax).
          scene.layers.map((layer, i) => (
            <div key={i} style={layerStyle(view.layer(layer.depth), width, height)}>
              <Img
                src={staticFile(layer.image)}
                style={{ width: "100%", height: "100%", objectFit: "cover" }}
              />
            </div>
          ))
        ) : (
          <div style={layerStyle(view.scene, width, height)}>
            {scene ? (
              <Img
                src={staticFile(scene.image)}
                style={{ width: "100%", height: "100%", objectFit: "cover" }}
              />
            ) : null}
          </div>
        )}
        <div style={layerStyle(view.heroes, width, height)}>
          {order.map(([who, spot]) => {
            const hero = heroes[who];
            const line = speaking(who, shot.lines, frame);
            const act = actAt(shot, who, frame);
            // A hero that faces the viewer draws the view its crossing shows while it walks
            // (T20), mirrored when it goes left; standing, it is the hero's own art.
            const way = act?.from && act.to && hero.facing === "front" ? viewOf(act.from, act.to) : "front";
            const art = way === "front" ? hero : (hero.views?.[way] ?? hero);
            const movement = act ? art.moves?.[act.move] : undefined;
            const pose = poseOf(art.rig, line, frame);
            // A flyer with no movement of its own now hovers (T22).
            const hover = art.moves?.[FLY];
            const played =
              act && movement
                ? turnsAt(movement, frame - act.start)
                : !act && hover && flies(art)
                  ? hoverAt(hover, who, frame)
                  : null;
            const flip = hero.facing === "front" ? way === "side" && spot.flip : spot.flip;
            return (
              <Hero
                key={who}
                svg={art.svg}
                rig={art.rig}
                // A moving hero's idle head sway stops: the movement owns its parts.
                pose={act && !line ? { ...pose, head: 0 } : pose}
                move={withOwn(played, art.rig, art.moves, frame)}
                flip={flip}
                air={spot.air ? (spot.air / spot.height) * art.rig.viewbox[1] : 0}
                style={{ left: spot.x, top: spot.y, width: spot.width, height: spot.height }}
              />
            );
          })}
        </div>
      </AbsoluteFill>
      {join.black > 0 ? (
        <AbsoluteFill style={{ backgroundColor: "#000", opacity: join.black }} />
      ) : null}
    </AbsoluteFill>
  );
};

// Later shots lie over earlier ones, so an incoming dissolve or whip covers the outgoing
// shot; the captions lie over every shot and stay still through the joins.
export const Reel: React.FC<Timeline> = (timeline) => (
  <AbsoluteFill style={{ backgroundColor: "#000" }}>
    {timeline.shots.map((shot) => {
      const { lead, trail } = span(shot);
      return (
        <Sequence
          key={shot.id}
          from={shot.start - lead}
          durationInFrames={shot.frames + lead + trail}
          name={shot.id}
        >
          <ShotView shot={shot} timeline={timeline} />
        </Sequence>
      );
    })}
    {timeline.captions.map((caption) => (
      <Sequence
        key={`${caption.line_id}@${caption.start}`}
        from={caption.start}
        durationInFrames={caption.frames}
        name={`caption ${caption.line_id}`}
      >
        <CaptionView
          caption={caption}
          at={timeline.captions_at}
          width={timeline.width}
          height={timeline.height}
        />
      </Sequence>
    ))}
    {timeline.audio.map((cue, index) => (
      // A cue plays from its frame to its own end, cut only by the end of the reel.
      <Sequence
        key={`${cue.kind}-${cue.id}-${index}`}
        from={cue.start}
        durationInFrames={Math.max(1, timeline.frames - cue.start)}
        name={`${cue.kind} ${cue.id}`}
        layout="none"
      >
        <Html5Audio src={staticFile(cue.audio)} />
      </Sequence>
    ))}
    {timeline.music ? (
      <Sequence
        from={timeline.music.start}
        durationInFrames={timeline.music.frames}
        name={`music ${timeline.music.id}`}
        layout="none"
      >
        <Html5Audio
          src={staticFile(timeline.music.audio)}
          volume={(frame) => timeline.music?.gains[frame] ?? 0}
        />
      </Sequence>
    ) : null}
  </AbsoluteFill>
);
