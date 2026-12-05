// The framing of every shot of a timeline, as the engine draws it (`src/camera.ts` over
// `src/stage.ts`, the code the Reel uses). Usage: node scripts/heads.mjs <timeline.json>
// Prints a JSON object by shot id: {"hidden": [hero ids], "cut": [{"who", "frame"}]}.
import { readFileSync } from "node:fs";
import { camera, cutHeads } from "../src/camera.ts";
import { spots } from "../src/stage.ts";

const timeline = JSON.parse(readFileSync(process.argv[2], "utf8"));
const { width, height } = timeline;
const rigs = Object.fromEntries(Object.entries(timeline.heroes).map(([id, h]) => [id, h.rig]));
const out = {};
for (const shot of timeline.shots) {
  const placed = spots(shot.frame, rigs, width, height);
  const hidden = [...camera(shot, placed, rigs, width, height, 0).hidden].sort();
  out[shot.id] = { hidden, cut: cutHeads(shot, placed, rigs, width, height) };
}
process.stdout.write(JSON.stringify(out));
