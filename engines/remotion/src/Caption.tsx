import { Fragment } from "react";
import { useCurrentFrame } from "remotion";
import { parts } from "./captions";
import { CAPTION_FONT } from "./fonts";
import type { Caption } from "./types";

// A line's caption over the picture (T09): the text as the project wrote it, never changed,
// inside the frame's safe area: in its upper band (`top`, clear of faces and of a phone's
// controls) or just above the controls (`bottom`), by the profile's `captions_at`. Word by
// word, the word being said is lit.
const LIT = "#ffd23f";

// The safe area in shares of the frame: where Shorts, Reels and TikTok draw no controls on a
// tall frame (at 1080 x 1920: top 260 px, sides 90 px, bottom 560 px); title safe on a wide one.
const SAFE_TALL = { top: 0.135, side: 0.083, bottom: 0.292 };
const SAFE_WIDE = { top: 0.1, side: 0.1, bottom: 0.1 };

export const CaptionView: React.FC<{
  caption: Caption;
  at: "top" | "bottom";
  width: number;
  height: number;
}> = ({ caption, at, width, height }) => {
  const local = useCurrentFrame();
  const size = Math.round(Math.min(width, height) * 0.065);
  const shown = parts(caption, local);
  const safe = height > width ? SAFE_TALL : SAFE_WIDE;
  return (
    <div
      style={{
        position: "absolute",
        left: width * safe.side,
        width: width * (1 - 2 * safe.side),
        ...(at === "bottom" ? { bottom: height * safe.bottom } : { top: height * safe.top }),
        display: "flex",
        justifyContent: "center",
        // Its own layer: Chrome then draws the text with grey anti-aliasing, never with
        // colour (LCD) fringes that depend on the machine, so captions match everywhere.
        willChange: "transform",
      }}
    >
      <div
        data-caption={caption.line_id}
        style={{
          fontFamily: `"${CAPTION_FONT}"`,
          fontWeight: 700,
          fontSize: size,
          lineHeight: 1.2,
          textAlign: "center",
          color: "#fff",
          WebkitTextStroke: `${(size * 0.14).toFixed(1)}px #000`,
          paintOrder: "stroke fill",
          whiteSpace: "pre-wrap",
        }}
      >
        {shown.map((part, index) => (
          <Fragment key={index}>
            {index ? " " : ""}
            <span style={part.lit ? { color: LIT } : undefined}>{part.text}</span>
          </Fragment>
        ))}
      </div>
    </div>
  );
};
