import { Fragment } from "react";
import { useCurrentFrame } from "remotion";
import { fontSize, LINE_HEIGHT, parts, safeArea, STROKE } from "./captions";
import { CAPTION_FONT } from "./fonts";
import type { Caption } from "./types";

// A line's caption over the picture (T09): the text as the project wrote it, never changed,
// inside the frame's safe area: in its upper band (`top`, the camera keeps heads below it,
// clear of a phone's controls) or just above the controls (`bottom`), by the profile's `captions_at`. Word by
// word, the word being said is lit.
const LIT = "#ffd23f";

export const CaptionView: React.FC<{
  caption: Caption;
  at: "top" | "bottom";
  width: number;
  height: number;
}> = ({ caption, at, width, height }) => {
  const local = useCurrentFrame();
  const size = fontSize(width, height);
  const shown = parts(caption, local);
  const safe = safeArea(width, height);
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
          lineHeight: LINE_HEIGHT,
          textAlign: "center",
          color: "#fff",
          WebkitTextStroke: `${(size * STROKE).toFixed(1)}px #000`,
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
