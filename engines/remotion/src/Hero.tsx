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
// A part with a `parent` (a shin) follows its parent's turn about the parent's pivot and then
// turns about its own (a bent knee). A head turn (`turn`, T16) narrows the head and shifts it
// toward the side it looks to, eyes and mouths go further; the ground shadow (a group with id
// `shadow`) stays on the ground while the figure goes up or down.
const poseCss = (scope: string, rig: Rig, pose: Pose, move: Turns | null, air = 0): string => {
  const part = (id: string) => `${scope} [id="${id}"]`;
  const visible = (id: string, on: boolean) =>
    `${part(id)}{display:${on ? "inline" : "none"} !important}`;
  const turn = (id: string, deg: number, [x, y]: [number, number]) =>
    `${part(id)}{transform:rotate(${deg.toFixed(2)}deg);transform-box:view-box;` +
    `transform-origin:${x}px ${y}px}`;
  const turns = move?.turns ?? {};
  const look = move?.turn ?? 0;
  const lift = pose.lift + (move?.lift ?? 0);
  const ground = lift + air; // how far down the shadow goes to stay on the ground
  const head = turns.head ?? pose.head;
  const [nx, ny] = rig.neck;
  // The turn a part has now: the movement's, else the gesture's (head and arms).
  const angle = (id: string): number =>
    turns[id] ??
    (id === "head" ? head : id === "arm-front" ? pose.front : id === "arm-back" ? pose.back : 0);
  // A part that follows its parent's turn about the parent's pivot, then turns about its own.
  const follow = (
    id: string,
    [px, py]: [number, number],
    parentDeg: number,
    own: [number, number] | null,
    deg: number,
  ): string =>
    `${part(id)}{transform-box:view-box;transform-origin:0 0;` +
    `transform:translate(${px}px,${py}px) rotate(${parentDeg.toFixed(2)}deg) ` +
    `translate(${-px}px,${-py}px)` +
    (own
      ? ` translate(${own[0]}px,${own[1]}px) rotate(${deg.toFixed(2)}deg) translate(${-own[0]}px,${-own[1]}px)`
      : "") +
    `}`;
  return [
    `${scope} svg{width:100%;height:100%;display:block;overflow:visible}`,
    visible("mouth-closed", pose.mouth === 0),
    visible("mouth-open", pose.mouth === 1),
    visible("mouth-wide", pose.mouth === 2),
    visible("eyes-open", !pose.eyesClosed),
    visible("eyes-closed", pose.eyesClosed),
    look
      ? `${part("head")}{transform:translateX(${(look * 7).toFixed(2)}px) rotate(${head.toFixed(2)}deg) ` +
        `scaleX(${(1 - 0.2 * Math.abs(look)).toFixed(3)});transform-box:view-box;transform-origin:${nx}px ${ny}px}`
      : turn("head", pose.head, rig.neck),
    turn("arm-front", pose.front, rig.front),
    turn("arm-back", pose.back, rig.back),
    ...(look
      ? [`${scope} [id^="eyes-"],${scope} [id^="mouth-"]{transform:translateX(${(look * 9).toFixed(2)}px)}`]
      : []),
    ...(ground ? [`${part("shadow")}{transform:translateY(${ground.toFixed(2)}px)}`] : []),
    // A playing movement turns its parts after the gesture, so it wins where both turn one.
    ...Object.entries(turns).flatMap(([id, deg]) => {
      const pivot = pivotOf(rig, id);
      if (!pivot) return [];
      if (id === "head" && look) return [];
      const parent = rig.points?.[id]?.parent;
      const above = parent ? pivotOf(rig, parent) : null;
      if (!parent || !above) return [turn(id, deg, pivot)];
      return [follow(id, above, angle(parent), pivot, deg)];
    }),
    // A held part (T17): a part with a `parent` that no movement turns follows its parent all
    // the same, so a prop stays in the hand while the arm swings.
    ...Object.entries(rig.points ?? {}).flatMap(([id, joints]) => {
      const above = joints.parent && !(id in turns) ? pivotOf(rig, joints.parent) : null;
      return joints.parent && above ? [follow(id, above, angle(joints.parent), null, 0)] : [];
    }),
  ].join("\n");
};

export const Hero: React.FC<{
  svg: string;
  rig: Rig;
  pose: Pose;
  move?: Turns | null;
  flip?: boolean; // mirrored: the hero walks leftwards
  air?: number; // viewBox units a flying hero is above its ground (T22): only the shadow knows
  style: React.CSSProperties;
}> = ({ svg, rig, pose, move = null, flip = false, air = 0, style }) => {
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
      <style>{poseCss(scope, rig, pose, move, air)}</style>
      {markup ? (
        <div style={{ width: "100%", height: "100%" }} dangerouslySetInnerHTML={{ __html: markup }} />
      ) : null}
    </div>
  );
};
