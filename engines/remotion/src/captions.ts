import type { Caption } from "./types";

// What a caption shows on a frame of its line: the line's own text, never changed. Word by
// word, every word stays on screen and the one being said is lit; the words, joined by
// single spaces, are the text (assets/v1 checks it). Only types are imported, so Node can
// run this file as it is (`scripts/captions.mjs`, the caption test).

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
