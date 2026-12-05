// The caption text of every frame of a timeline, as the engine draws it (`src/captions.ts`,
// the same code the Caption component uses). Usage: node scripts/captions.mjs <timeline.json>
// Prints a JSON list, one entry per frame: {"line_id", "text"} or null.
import { readFileSync } from "node:fs";
import { captionAt, shown } from "../src/captions.ts";

const timeline = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = [];
for (let frame = 0; frame < timeline.frames; frame++) {
  const caption = captionAt(timeline.captions, frame);
  out.push(caption ? { line_id: caption.line_id, text: shown(caption, frame - caption.start) } : null);
}
process.stdout.write(JSON.stringify(out));
