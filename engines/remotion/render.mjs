// The video of one staged timeline, the same bytes on every run (spec AC 2, architecture
// part 10). Remotion's own video path hands raw frames to its encoder and its output
// differs in a few pixels from run to run; its PNG frames and x264 on the same frames do
// not. So: bundle once, open the browser once, render the audio to WAV, then stream the
// PNG frames in order into ffmpeg with fixed encoder settings and no metadata.
// Usage: node render.mjs <job.json>, the job being
// {"props": "<timeline.json>", "public": "<dir>", "audio": "<wav>", "out": "<mp4>"}.
import { spawn } from "node:child_process";
import { readFileSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderFrames, renderMedia, selectComposition } from "@remotion/renderer";

const here = path.dirname(fileURLToPath(import.meta.url));
const job = JSON.parse(readFileSync(process.argv[2], "utf8"));
const inputProps = JSON.parse(readFileSync(job.props, "utf8"));
const remotion = path.join(here, "node_modules", ".bin", "remotion");

// x264's output depends on its thread count: fix it, so the host's cores do not matter.
const encode = (fps) => [
  "ffmpeg", "-v", "error", "-y",
  "-f", "image2pipe", "-c:v", "png", "-framerate", String(fps), "-i", "-",
  "-i", job.audio,
  "-map", "0:v", "-map", "1:a",
  "-c:v", "libx264", "-threads:v", "4", "-crf", "18", "-pix_fmt", "yuv420p",
  "-c:a", "aac", "-b:a", "320k",
  "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
  "-flags:a", "+bitexact", "-movflags", "+faststart",
  job.out,
];

function encoder(fps) {
  const proc = spawn(remotion, encode(fps), { stdio: ["pipe", "inherit", "inherit"] });
  const done = new Promise((resolve, reject) => {
    proc.on("error", reject);
    proc.on("close", (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exit ${code}`))));
  });
  return { proc, done };
}

// Frames finish out of order across the browser's tabs; write them to ffmpeg in order.
function inOrder(sink) {
  const waiting = new Map();
  let next = 0;
  let chain = Promise.resolve();
  const write = (buffer) =>
    new Promise((resolve, reject) => {
      sink.write(buffer, (err) => (err ? reject(err) : resolve()));
    });
  return {
    add(buffer, frame) {
      waiting.set(frame, buffer);
      while (waiting.has(next)) {
        const ready = waiting.get(next);
        waiting.delete(next);
        next += 1;
        chain = chain.then(() => write(ready));
      }
    },
    flushed: () => chain,
    count: () => next,
  };
}

const serveUrl = await bundle({
  entryPoint: path.join(here, "src", "index.ts"),
  publicDir: job.public,
});
// The bundle is a folder under /tmp (about 45 MB); nothing else removes it, so it goes with
// the run, whether the render ends or fails (T19).
let browser = null;
try {
  browser = await openBrowser("chrome", { logLevel: "warn" });
  const common = { serveUrl, inputProps, puppeteerInstance: browser, logLevel: "warn" };
  const composition = await selectComposition({ ...common, id: "Reel" });
  await renderMedia({
    ...common,
    composition,
    codec: "wav",
    outputLocation: job.audio,
    sampleRate: 48000,
    enforceAudioTrack: true, // a silent reel still carries a track as long as the video
    overwrite: true,
  });
  const { proc, done } = encoder(composition.fps);
  const frames = inOrder(proc.stdin);
  await renderFrames({
    ...common,
    composition,
    imageFormat: "png",
    outputDir: null,
    onStart: () => undefined,
    onFrameUpdate: () => undefined,
    onFrameBuffer: (buffer, frame) => frames.add(buffer, frame),
  });
  await frames.flushed();
  proc.stdin.end();
  await done;
  if (frames.count() !== composition.durationInFrames) {
    throw new Error(`encoded ${frames.count()} of ${composition.durationInFrames} frames`);
  }
} finally {
  await browser?.close({ silent: true });
  rmSync(serveUrl, { recursive: true, force: true });
}
