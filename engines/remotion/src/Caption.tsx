import { Fragment } from "react";
import { useCurrentFrame } from "remotion";
import { parts } from "./captions";
import { CAPTION_FONT } from "./fonts";
import type { Caption } from "./types";

// A line's caption over the picture (T09): the text as the project wrote it, never changed,
// in the lower part of the frame, above where a phone's controls sit. Word by word, the
// word being said is lit.
const LIT = "#ffd23f";

export const CaptionView: React.FC<{ caption: Caption; width: number; height: number }> = ({
  caption,
  width,
  height,
}) => {
  const local = useCurrentFrame();
  const size = Math.round(Math.min(width, height) * 0.065);
  const shown = parts(caption, local);
  return (
    <div
      style={{
        position: "absolute",
        left: width * 0.07,
        width: width * 0.86,
        top: height * 0.7,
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
