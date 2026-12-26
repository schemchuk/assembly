// The framing of every shot of a timeline, as the engine draws it (`src/camera.ts` over
// `src/stage.ts`, the code the Reel uses). Usage: node scripts/heads.mjs <timeline.json>
// Prints a JSON object by shot id: {"hidden": [hero ids], "cut": [{"who", "frame"}],
// "covered": [{"who", "frame"}] (a head under the captions),
// "x": {hero id: the centre x of a crossing hero at 0, 1/4, 1/2, 3/4 and the end of its act},
// "feet": {hero id: the y of its feet at the same frames}}.
import { readFileSync } from "node:fs";
import { camera, coveredHeads, cutHeads } from "../src/camera.ts";
import { clearOf } from "../src/captions.ts";
import { stageOf } from "../src/stage.ts";

const timeline = JSON.parse(readFileSync(process.argv[2], "utf8"));
const { width, height } = timeline;
const rigs = Object.fromEntries(Object.entries(timeline.heroes).map(([id, h]) => [id, h.rig]));
const clear = clearOf(timeline.captions, timeline.captions_at, width, height);
const out = {};
for (const shot of timeline.shots) {
  const stage = stageOf(shot, rigs, width, height);
  const { mid: placed, reach } = stage;
  const x = {};
  const feet = {};
  for (const act of (shot.acts ?? []).filter((a) => a.from && stage.mid.has(a.who))) {
    const along = [0, 0.25, 0.5, 0.75, 1].map((k) =>
      stage.at(act.start + Math.round(k * (act.frames - 1))).get(act.who),
    );
    x[act.who] = along.map((spot) => spot.x + spot.width / 2);
    feet[act.who] = along.map((spot) => spot.y + spot.height);
  }
  const view = camera(shot, placed, rigs, width, height, 0, undefined, reach, clear);
  out[shot.id] = {
    hidden: [...view.hidden].sort(),
    cut: cutHeads(shot, placed, rigs, width, height, reach, clear),
    covered: coveredHeads(shot, placed, rigs, width, height, clear, reach),
  };
  if (Object.keys(x).length) Object.assign(out[shot.id], { x, feet });
}
process.stdout.write(JSON.stringify(out));
