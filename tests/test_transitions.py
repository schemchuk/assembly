"""Transitions, captions and the audio track (T09).

The joins and captions are resolved in the timeline (`assembly.timing`), so they are tested
here without the engine; the caption text the engine draws comes from
`engines/remotion/src/captions.ts`, run by Node over the sample timeline and compared with
the assets character for character. The golden frames mid-transition are in
`test_golden.py`, the audio length in `test_render.py`.
"""

import copy
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from assembly import assets as assets_mod
from assembly import engine, golden, timing
from assembly import plan as plan_mod
from assembly.capabilities import DEFAULT
from assembly.check import check

KINDS = ["cut", "match_cut", "smash_cut", "jump_cut", "whip", "dissolve", "fade", "end"]


def timeline() -> dict[str, Any]:
    return golden.sample_timeline(plan_path=golden.TRANSITIONS)[0]


def shot(frames: int, kind: str) -> dict[str, Any]:
    return {"frames": frames, "transition": kind, "lines": []}


def test_the_sample_plan_has_every_transition() -> None:
    assert [s["transition"] for s in timeline()["shots"]] == KINDS
    assert sorted(KINDS) == sorted(DEFAULT.transitions)


def test_cuts_take_no_frames_and_windows_take_their_halves() -> None:
    shots = {s["transition"]: s for s in timeline()["shots"]}
    for kind in ("cut", "match_cut", "smash_cut", "jump_cut", "end"):
        assert shots[kind]["out"] == {"kind": kind, "frames": 0}
    fps = 30
    for kind in ("whip", "dissolve", "fade"):
        assert shots[kind]["out"]["frames"] == round(timing.TRANSITION_HALF_S[kind] * fps)
    # The next shot comes in the way the previous one leaves.
    line = timeline()["shots"]
    for before, after in zip(line, line[1:], strict=False):
        assert after["in"] == before["out"]
    assert line[0]["in"] == {"kind": "cut", "frames": 0}


def test_a_join_takes_at_most_half_of_either_shot() -> None:
    shots = [shot(30, "dissolve"), shot(6, "dissolve"), shot(30, "cut")]
    timing.join(shots, 30)
    assert shots[0]["out"]["frames"] == 3  # the 6-frame shot gives half
    assert shots[1]["out"]["frames"] == 3
    assert shots[1]["in"]["frames"] + shots[1]["out"]["frames"] <= shots[1]["frames"]


def test_the_last_shot_ends_unless_it_fades() -> None:
    for kind, frames in (("dissolve", 0), ("whip", 0), ("cut", 0), ("end", 0), ("fade", 9)):
        shots = [shot(45, "cut"), shot(45, kind)]
        timing.join(shots, 30)
        assert shots[-1]["out"] == {"kind": kind, "frames": frames}


def test_transitions_move_nothing_in_time() -> None:
    line = timeline()
    for before, after in zip(line["shots"], line["shots"][1:], strict=False):
        assert after["start"] == before["start"] + before["frames"]
    assert line["frames"] == sum(s["frames"] for s in line["shots"])


def test_end_before_the_last_shot_fails_the_check(tmp_path: Path) -> None:
    doc = json.loads(golden.TRANSITIONS.read_text(encoding="utf-8"))
    doc["shots"][2]["transition"] = "end"
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    found = plan_mod.load(path)
    problems = check(found, assets_mod.load(golden.SAMPLES / "assets.yaml"), DEFAULT)
    assert problems == ["shot 't3-smash-cut': transition: 'end' only closes the last shot"]


def assets_doc() -> assets_mod.Assets:
    return assets_mod.load(golden.SAMPLES / "assets.yaml")


@pytest.mark.parametrize("mode", ["line", "words", "none"])
def test_caption_modes(mode: str) -> None:
    line = timeline()
    out = timing.captions(line["shots"], mode, line["fps"])
    if mode == "none":
        assert out == []
        return
    voice = assets_doc().by_id("voice")
    assert joined(out) == {i: voice[i]["text"] for i in joined(out)}
    with_words = [c for c in out if "words" in c]
    assert bool(with_words) == (mode == "words")
    for caption in with_words:
        assert " ".join(w["text"] for w in caption["words"]) == caption["text"]


def joined(captions: list[dict[str, Any]]) -> dict[str, str]:
    """Each line's pages, in order, joined by one space: the line's text."""
    out: dict[str, list[str]] = {}
    for c in captions:
        out.setdefault(c["line_id"], []).append(c["text"])
    return {k: " ".join(v) for k, v in out.items()}


LONG_DE = (
    "Die Buchhaltung ist empört: „Warum bellt uns Ihr Skript um sechs an?“ Hunde, die "
    "bellen, beißen nicht. Gefährlich ist der Bericht, der still und falsch ist."
)


@pytest.mark.parametrize(
    "text", [LONG_DE, "Kurz.", "Ну що, «бджілко», ґави ловиш?  Ага — ще й як!"]
)
def test_pages_give_the_text_back_and_fit_three_rows(text: str) -> None:
    chars = timing.row_chars(1080, 1920)
    got = timing.pages(text, chars)
    assert " ".join(got) == text
    for page in got:
        assert timing._rows(page.split(), chars) <= timing.CAPTION_ROWS or " " not in page


def test_a_long_line_comes_in_pages_over_its_frames() -> None:
    shots = [{"lines": [{"id": "l1", "start": 10, "frames": 300, "text": LONG_DE}]}]
    out = timing.captions(shots, "line", 30)
    assert len(out) > 1
    assert joined(out) == {"l1": LONG_DE}
    assert out[0]["start"] == 10
    for a, b in zip(out, out[1:], strict=False):
        assert a["start"] + a["frames"] == b["start"]
    assert out[-1]["start"] + out[-1]["frames"] == 310


def test_word_pages_start_at_their_first_word() -> None:
    words = [{"text": w, "start_s": i * 0.3} for i, w in enumerate(LONG_DE.split(" "))]
    line = {"id": "l1", "start": 0, "frames": 900, "text": LONG_DE, "words": words}
    out = timing.captions([{"lines": [line]}], "words", 30)
    assert len(out) > 1
    for c in out:
        assert " ".join(w["text"] for w in c["words"]) == c["text"]
        assert c["words"][0]["start"] == 0


def test_audio_track_holds_every_line_and_sound() -> None:
    line = timeline()
    cues = {(c["kind"], c["id"]): c["start"] for c in line["audio"]}
    for s in line["shots"]:
        for spoken in s["lines"]:
            assert cues[("voice", spoken["id"])] == spoken["start"]
        if "sound" in s:
            assert cues[("sound", s["sound"]["id"])] == s["start"]
    assert ("sound", "knock") in cues


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def drawn_captions(line: dict[str, Any], tmp_path: Path) -> list[dict[str, str] | None]:
    props = tmp_path / "timeline.json"
    props.write_text(json.dumps(line, ensure_ascii=False), encoding="utf-8")
    script = engine.ENGINE_DIR / "scripts" / "captions.mjs"
    done = subprocess.run(
        ["node", "--no-warnings", str(script), str(props)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    found: list[dict[str, str] | None] = json.loads(done.stdout)
    return found


@needs_node
@pytest.mark.parametrize("mode", ["line", "words"])
def test_drawn_caption_text_equals_the_asset_text(mode: str, tmp_path: Path) -> None:
    line = copy.deepcopy(timeline())
    line["captions"] = timing.captions(line["shots"], mode, line["fps"])
    voice = assets_doc().by_id("voice")
    drawn = drawn_captions(line, tmp_path)
    assert len(drawn) == line["frames"]
    texts = {
        f: c["text"] for c in line["captions"] for f in range(c["start"], c["start"] + c["frames"])
    }
    windows = {
        f: c["line_id"]
        for c in line["captions"]
        for f in range(c["start"], c["start"] + c["frames"])
    }
    for frame, shown in enumerate(drawn):
        if frame not in windows:
            assert shown is None, frame
            continue
        assert shown is not None
        assert shown["line_id"] == windows[frame]
        assert shown["text"] == texts[frame], frame  # char for char
    assert joined(line["captions"]) == {i: voice[i]["text"] for i in joined(line["captions"])}


@needs_node
def test_drawn_captions_keep_any_script_verbatim(tmp_path: Path) -> None:
    text = "Ну що, «бджілко», ґави ловиш?  Ага — ще й як!"
    words = text.split(" ")
    line = {
        "frames": 40,
        "captions": [
            {
                "line_id": "x",
                "start": 5,
                "frames": 30,
                "text": text,
                "words": [{"text": w, "start": i * 3} for i, w in enumerate(words)],
            }
        ],
    }
    drawn = drawn_captions(line, tmp_path)
    assert {d["text"] for d in drawn if d} == {text}
