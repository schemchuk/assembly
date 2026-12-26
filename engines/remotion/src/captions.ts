import type { Caption } from "./types";

// What a caption shows on a frame of its line: the line's own text, never changed. Word by
// word, every word stays on screen and the one being said is lit; the words, joined by
// single spaces, are the text (assets/v1 checks it). Only types are imported, so Node can
// run this file as it is (`scripts/captions.mjs`, the caption test).

// Where and how large the captions are drawn (`Caption.tsx`), and so how much of the top of
// the frame they can take: the camera keeps every head below that (`clearOf`).
// The safe area in shares of the frame: where Shorts, Reels and TikTok draw no controls on a
// tall frame (at 1080 x 1920: top 260 px, sides 90 px, bottom 560 px); title safe on a wide one.
export const SAFE_TALL = { top: 0.135, side: 0.083, bottom: 0.292 };
export const SAFE_WIDE = { top: 0.1, side: 0.1, bottom: 0.1 };
export const LINE_HEIGHT = 1.2;
export const STROKE = 0.14; // of the font size: the black outline
export const ROWS = 3; // at most this many rows at once (`assembly.timing.CAPTION_ROWS`)
const GAP = 0.02; // of the frame height, between the tallest caption and a head

export const safeArea = (width: number, height: number) => (height > width ? SAFE_TALL : SAFE_WIDE);

export const fontSize = (width: number, height: number): number =>
  Math.round(Math.min(width, height) * 0.065);

// The share of the frame height from the top that heads stay out of: the tallest caption at
// the top plus a gap. 0 when the reel has no captions, or has them at the bottom.
export const clearOf = (
  captions: Caption[],
  at: "top" | "bottom",
  width: number,
  height: number,
): number => {
  if (at !== "top" || !captions.length) return 0;
  const size = fontSize(width, height);
  return safeArea(width, height).top + (size * (ROWS * LINE_HEIGHT + STROKE / 2)) / height + GAP;
};

export type Part = { text: string; lit: boolean };

export const parts = (caption: Caption, local: number): Part[] => {
  if (!caption.words) return [{ text: caption.text, lit: false }];
  let said = -1;
  caption.words.forEach((word, index) => {
    if (word.start <= local) said = index;
  });
  return caption.words.map((word, index) => ({ text: word.text, lit: index === said }));
};

// The text a frame shows, as the parts are drawn: words with one space between them.
export const shown = (caption: Caption, local: number): string =>
  parts(caption, local)
    .map((part) => part.text)
    .join(" ");

// The caption on an absolute frame of the reel, or null.
export const captionAt = (captions: Caption[], frame: number): Caption | null =>
  captions.find((c) => frame >= c.start && frame < c.start + c.frames) ?? null;
