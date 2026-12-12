# Samples

Generic assets made for this repo for the golden frames (ADR 009), all CC0-1.0:

- `heroes/hero.svg`: a sample hero with the standard part ids of assets/v1; both cast ids of
  the sample (`hero-a`, `hero-b`) use it.
- `scenes/room.svg`: a plain room.
- `voice/*.wav`: synthetic tones in syllables, and `sounds/knock.wav`, a synthetic knock;
  written by `uv run python -m assembly.golden --voice`.
- `heroes/rig-human.svg`, `scenes/layers/*.svg`, `assets-rig.yaml` (`assets/v1.5`): a sample
  human rig with hip and knee points and a `walk` as data, and a three-layer scene (T12).
- `walk.json` (`shotplan/v1`): one shot where `assets-rig.yaml`'s `acts` make the rig walk
  in place; the four phases and the closing fifth are golden frames (T13).
- `cross.json` (`shotplan/v1`) with `assets-cross.yaml`: the same rig crosses the frame left to
  right and back (`acts` with `from`, `to`); start, middle and end are golden frames (T14).
- `layers.json` (`shotplan/v1`) with `assets-layers.yaml` (`assets/v1.5`): a hero before the
  three-layer scene under `push_in` and `truck`, profile `parallax: 0.5` (T15).
- `places.json` (`shotplan/v1.3`) with `assets-places.yaml`: two shots, one in the layered
  meadow and one in the room, each by its `place`; golden frames `places-p1`, `places-p2` (T21).
- `heroes/rig-quadruped.svg`, `assets-quadruped.yaml`, `quadruped.json`: a four-legged rig (side view) with a four-beat walk and a swishing tail; the four beats and the closing fifth are golden frames `quad-1`..`quad-5` (T18).
- `heroes/rig-flyer.svg`, `assets-fly.yaml`, `fly.json`: a flying rig with no legs, wings on
  their own loop (`flap`) and a `fly` bob; it hovers in one shot and flies across along an arc
  in the next; golden frames `fly-hover-a|b`, `fly-cross-start|mid|end` (T22).
- `plan.json` (`shotplan/v1`) and `assets.yaml` (`assets/v1.2`, captions word by word; line
  `l1` has word timings): six shots that show idle, a blink, talking, each pose and depth.
- `camera.json` (`shotplan/v1`): one silent shot per camera size, angle and move (T08).
- `transitions.json` (`shotplan/v1`): one shot per transition, a line word by word, a line
  whole and a sound (T09).

No consumer's heroes or scenes belong here; their golden tests live in their own repos.
