// The framing of every shot of a timeline, as the engine draws it (`src/camera.ts` over
// `src/stage.ts`, the code the Reel uses). Usage: node scripts/heads.mjs <timeline.json>
// Prints a JSON object by shot id: {"hidden": [hero ids], "cut": [{"who", "frame"}],
// "x": {hero id: the centre x of a crossing hero at 0, 1/4, 1/2, 3/4 and the end of its act},
// "feet": {hero id: the y of its feet at the same frames}}.
import { readFileSync } from "node:fs";
import { camera, cutHeads } from "../src/camera.ts";
import { stageOf } from "../src/stage.ts";

const timeline = JSON.parse(readFileSync(process.argv[2], "utf8"));
const { width, height } = timeline;
const rigs = Object.fromEntries(Object.entries(timeline.heroes).map(([id, h]) => [id, h.rig]));
const out = {};
for (const shot of timeline.shots) {
  const stage = stageOf(shot, rigs, width, height);
  const { mid: placed, reach } = stage;
  const x = {};
  const feet = {};
  for (const act of (shot.acts ?? []).filter((a) => a.from)) {
    const along = [0, 0.25, 0.5, 0.75, 1].map((k) =>
      stage.at(act.start + Math.round(k * (act.frames - 1))).get(act.who),
    );
    x[act.who] = along.map((spot) => spot.x + spot.width / 2);
    feet[act.who] = along.map((spot) => spot.y + spot.height);
  }
  const hidden = [...camera(shot, placed, rigs, width, height, 0, undefined, reach).hidden].sort();
  out[shot.id] = { hidden, cut: cutHeads(shot, placed, rigs, width, height, reach) };
  if (Object.keys(x).length) Object.assign(out[shot.id], { x, feet });
}
process.stdout.write(JSON.stringify(out));
