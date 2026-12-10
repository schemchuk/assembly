import { useEffect, useId, useState } from "react";
import { cancelRender, continueRender, delayRender, staticFile } from "remotion";
import type { Turns } from "./move";
import type { Pose } from "./pose";
import type { Rig } from "./types";

// A hero: the project's SVG inserted as is (the art stays the project's file), its parts
// switched and turned by CSS scoped to this instance. Part ids are fixed by assets/v1.

// One fetch per SVG for the whole render.
const cache = new Map<string, Promise<string>>();
const loadSvg = (url: string): Promise<string> => {
  let found = cache.get(url);
  if (!found) {
    found = fetch(url).then((r) => {
      if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
      return r.text();
    });
    cache.set(url, found);
  }
  return found;
};

const useSvg = (path: string): string | null => {
  const [markup, setMarkup] = useState<string | null>(null);
  const [handle] = useState(() => delayRender(`hero ${path}`));
  useEffect(() => {
    loadSvg(staticFile(path))
      .then((text) => {
        setMarkup(text);
        continueRender(handle);
      })
      .catch((err: unknown) => cancelRender(err));
  }, [path, handle]);
  return markup;
};

// What a turn goes around: the neck, shoulder points for head and arms, else the part's own
// `points[part].pivot` (assets/v1.5; the loader refuses a turned part without one).
const FIXED_PIVOTS: Record<string, "neck" | "front" | "back"> = {
  head: "neck",
  "arm-front": "front",
  "arm-back": "back",
};
const pivotOf = (rig: Rig, id: string): [number, number] | null =>
  id in FIXED_PIVOTS ? rig[FIXED_PIVOTS[id]] : (rig.points?.[id]?.pivot ?? null);

// The SVG's own inline `display` is overridden with !important; turns use viewBox units.
const poseCss = (scope: string, rig: Rig, pose: Pose, move: Turns | null): string => {
  const part = (id: string) => `${scope} [id="${id}"]`;
  const visible = (id: string, on: boolean) =>
    `${part(id)}{display:${on ? "inline" : "none"} !important}`;
  const turn = (id: string, deg: number, [x, y]: [number, number]) =>
    `${part(id)}{transform:rotate(${deg.toFixed(2)}deg);transform-box:view-box;` +
    `transform-origin:${x}px ${y}px}`;
  return [
    `${scope} svg{width:100%;height:100%;display:block;overflow:visible}`,
    visible("mouth-closed", pose.mouth === 0),
    visible("mouth-open", pose.mouth === 1),
    visible("mouth-wide", pose.mouth === 2),
    visible("eyes-open", !pose.eyesClosed),
    visible("eyes-closed", pose.eyesClosed),
    turn("head", pose.head, rig.neck),
    turn("arm-front", pose.front, rig.front),
    turn("arm-back", pose.back, rig.back),
    // A playing movement turns its parts after the gesture, so it wins where both turn one.
    ...Object.entries(move?.turns ?? {}).flatMap(([id, deg]) => {
      const pivot = pivotOf(rig, id);
      return pivot ? [turn(id, deg, pivot)] : [];
    }),
  ].join("\n");
};

export const Hero: React.FC<{
  svg: string;
  rig: Rig;
  pose: Pose;
  move?: Turns | null;
  flip?: boolean; // mirrored: the hero walks leftwards
  style: React.CSSProperties;
}> = ({ svg, rig, pose, move = null, flip = false, style }) => {
  const markup = useSvg(svg);
  const instance = useId(); // the same SVG may stand twice in one frame
  const scope = `[data-hero="${instance}"]`;
  const lift = ((pose.lift + (move?.lift ?? 0)) / rig.viewbox[1]) * 100;
  const sway = move?.sway ?? 0;
  return (
    <div
      data-hero={instance}
      style={{
        position: "absolute",
        transform:
          `translateY(${-lift}%)${sway ? ` rotate(${sway.toFixed(2)}deg)` : ""}` +
          (flip ? " scaleX(-1)" : ""),
        transformOrigin: "50% 100%", // the feet
        ...style,
      }}
    >
      <style>{poseCss(scope, rig, pose, move)}</style>
      {markup ? (
        <div style={{ width: "100%", height: "100%" }} dangerouslySetInnerHTML={{ __html: markup }} />
      ) : null}
    </div>
  );
};
