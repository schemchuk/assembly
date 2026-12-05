// Still frames of one staged timeline (golden frames, ADR 009): bundle once, open the
// headless browser once, render each named frame to <out>/<name>.png.
// Usage: node stills.mjs <job.json>, the job being
// {"props": "<timeline.json>", "public": "<dir>", "out": "<dir>", "frames": {"<name>": <n>}}.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderStill, selectComposition } from "@remotion/renderer";

const here = path.dirname(fileURLToPath(import.meta.url));
const job = JSON.parse(readFileSync(process.argv[2], "utf8"));
const inputProps = JSON.parse(readFileSync(job.props, "utf8"));

const serveUrl = await bundle({
  entryPoint: path.join(here, "src", "index.ts"),
  publicDir: job.public,
});
const browser = await openBrowser("chrome", { logLevel: "warn" });
try {
  const composition = await selectComposition({
    serveUrl,
    id: "Reel",
    inputProps,
    puppeteerInstance: browser,
    logLevel: "warn",
  });
  for (const [name, frame] of Object.entries(job.frames)) {
    await renderStill({
      composition,
      serveUrl,
      inputProps,
      frame,
      output: path.join(job.out, `${name}.png`),
      imageFormat: "png",
      puppeteerInstance: browser,
      overwrite: true,
      logLevel: "warn",
    });
  }
} finally {
  await browser.close({ silent: true });
}
