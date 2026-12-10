"""`assets/v1` loader (T02): samples validate; every refusal names the asset."""

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from assembly.assets import HERO_PARTS, AssetsError, load

SAMPLES = Path(__file__).resolve().parent.parent / "schema" / "samples"
SAMPLE_FILES = sorted(SAMPLES.glob("assets-*.yaml"))
RIGHTS = {"source": "made for the test", "licence": "CC0-1.0", "commercial": True}
HERO_SVG = "<svg viewBox='0 0 300 400'>" + "".join(f'<g id="{p}"/>' for p in HERO_PARTS) + "</svg>"

BASE: dict[str, Any] = {
    "contract": "assets/v1",
    "project": "test",
    "profiles": {"short": {"aspect": "9:16", "width": 1080, "height": 1920, "fps": 30}},
    "heroes": [
        {
            "id": "ann",
            "svg": "heroes/ann.svg",
            "rig": {
                "viewbox": [300, 400],
                "neck": [150, 160],
                "front": [180, 182],
                "back": [120, 182],
            },
            "poses": ["idle", "talking"],
            **RIGHTS,
            "ai_generated": False,
        }
    ],
    "scenes": [{"id": "yard", "image": "scenes/yard.svg", **RIGHTS, "ai_generated": True}],
    "voice": [
        {
            "id": "L1",
            "who": "ann",
            "text": "Did you  hear?",
            "audio": "voice/L1.wav",
            "words": [
                {"text": "Did", "start_s": 0, "end_s": 0.2},
                {"text": "you", "start_s": 0.2, "end_s": 0.3},
                {"text": "hear?", "start_s": 0.3, "end_s": 0.6},
            ],
            **RIGHTS,
            "ai_generated": False,
        }
    ],
    "sounds": [{"id": "creak", "audio": "sounds/creak.ogg", **RIGHTS, "ai_generated": False}],
}


def project(tmp_path: Path, doc: dict[str, Any], files: bool = True) -> Path:
    """Write the YAML and (by default) every file BASE names into a project folder."""
    if files:
        for rel, content in {
            "heroes/ann.svg": HERO_SVG,
            "scenes/yard.svg": "<svg/>",
            "voice/L1.wav": "RIFF",
            "sounds/creak.ogg": "OggS",
        }.items():
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / rel).write_text(content, encoding="utf-8")
    path = tmp_path / "assets.yaml"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    return path


def refused(path: Path, **kwargs: Any) -> list[str]:
    with pytest.raises(AssetsError) as exc:
        load(path, **kwargs)
    return exc.value.problems


def doc_with(**changes: Any) -> dict[str, Any]:
    doc = copy.deepcopy(BASE)
    doc.update(changes)
    return doc


def test_there_are_samples_for_short_and_long() -> None:
    names = [p.name for p in SAMPLE_FILES]
    assert {"assets-long-16x9.yaml", "assets-short-9x16.yaml"} <= set(names)


@pytest.mark.parametrize("sample", SAMPLE_FILES, ids=lambda p: p.stem)
def test_every_sample_validates(sample: Path) -> None:
    assets = load(sample, check_files=False)
    assert assets.doc["contract"].startswith("assets/v1")


def test_long_sample_covers_room_for_producer_channels() -> None:
    doc = load(SAMPLES / "assets-long-16x9.yaml", check_files=False).doc
    assert {p["aspect"] for p in doc["profiles"].values()} == {"16:9"}
    assert doc["stills"] and doc["clips"]
    assert all("who" not in line and line["words"] for line in doc["voice"])


def test_full_project_loads_and_resolves(tmp_path: Path) -> None:
    assets = load(project(tmp_path, BASE))
    assert assets.root == tmp_path.resolve()
    assert assets.resolve(assets.by_id("heroes")["ann"]["svg"]) == (tmp_path / "heroes/ann.svg")
    assert list(assets.by_id("voice")) == ["L1"]
    assert assets.items("clips") == []


def test_asset_without_licence_is_refused(tmp_path: Path) -> None:
    doc = doc_with()
    del doc["heroes"][0]["licence"]
    assert refused(project(tmp_path, doc)) == ["hero 'ann': no licence"]


def test_asset_without_commercial_use_is_refused(tmp_path: Path) -> None:
    doc = doc_with()
    doc["sounds"][0].update(licence="CC-BY-NC-4.0", commercial=False)
    assert refused(project(tmp_path, doc)) == [
        "sound 'creak': licence 'CC-BY-NC-4.0' forbids commercial use"
    ]


def test_missing_rights_field_names_the_asset(tmp_path: Path) -> None:
    doc = doc_with()
    del doc["scenes"][0]["ai_generated"]
    assert refused(project(tmp_path, doc)) == [
        "scene 'yard': 'ai_generated' is a required property"
    ]


def test_path_leaving_the_project_is_refused(tmp_path: Path) -> None:
    doc = doc_with()
    doc["voice"][0]["audio"] = "../elsewhere/L1.wav"
    problems = refused(project(tmp_path, doc), check_files=False)
    assert problems == ["voice line 'L1': path '../elsewhere/L1.wav' leaves the project folder"]


def test_absolute_path_is_refused(tmp_path: Path) -> None:
    doc = doc_with()
    doc["scenes"][0]["image"] = "/etc/passwd"
    assert refused(project(tmp_path, doc), check_files=False) == [
        "scene 'yard': path '/etc/passwd' must be relative to the YAML, with / separators"
    ]


def test_symlink_out_of_the_project_is_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "creak.ogg").write_text("OggS", encoding="utf-8")
    root = tmp_path / "proj"
    root.mkdir()
    path = project(root, BASE)
    (root / "sounds/creak.ogg").unlink()
    (root / "sounds/creak.ogg").symlink_to(outside / "creak.ogg")
    assert refused(path) == ["sound 'creak': path 'sounds/creak.ogg' leaves the project folder"]


def test_layer_path_is_checked(tmp_path: Path) -> None:
    doc = doc_with()
    doc["scenes"][0]["layers"] = [{"image": "../../sky.png", "depth": 1}]
    assert refused(project(tmp_path, doc)) == [
        "scene 'yard': path '../../sky.png' leaves the project folder"
    ]


def test_yaml_in_a_subfolder_may_point_up_inside_root(tmp_path: Path) -> None:
    project(tmp_path, BASE)
    sub = tmp_path / "assembly"
    sub.mkdir()
    path = sub / "assets.yaml"
    doc = doc_with()
    doc["sounds"][0]["audio"] = "../sounds/creak.ogg"
    doc["heroes"][0]["svg"] = "../heroes/ann.svg"
    doc["scenes"][0]["image"] = "../scenes/yard.svg"
    doc["voice"][0]["audio"] = "../voice/L1.wav"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    assert load(path, root=tmp_path).root == tmp_path.resolve()
    assert "leaves the project folder" in refused(path)[0]


def test_missing_file_is_refused(tmp_path: Path) -> None:
    path = project(tmp_path, BASE)
    (tmp_path / "voice/L1.wav").unlink()
    assert refused(path) == ["voice line 'L1': file 'voice/L1.wav' not found"]


def test_hero_svg_without_part_ids_is_refused(tmp_path: Path) -> None:
    path = project(tmp_path, BASE)
    (tmp_path / "heroes/ann.svg").write_text(
        HERO_SVG.replace('id="mouth-wide"', 'id="grin"').replace('id="legs"', ""),
        encoding="utf-8",
    )
    assert refused(path) == ["hero 'ann': SVG 'heroes/ann.svg' lacks part ids legs, mouth-wide"]


def test_duplicate_id_is_refused(tmp_path: Path) -> None:
    doc = doc_with()
    doc["sounds"].append(copy.deepcopy(doc["sounds"][0]))
    assert refused(project(tmp_path, doc)) == ["sound 'creak': duplicate id"]


def test_word_timings_must_spell_the_text(tmp_path: Path) -> None:
    doc = doc_with()
    doc["voice"][0]["words"][2]["text"] = "hear"
    assert refused(project(tmp_path, doc)) == [
        "voice line 'L1': word timings do not spell the text verbatim"
    ]


def test_word_timings_must_be_in_order(tmp_path: Path) -> None:
    doc = doc_with()
    doc["voice"][0]["words"][1].update(start_s=0.5, end_s=0.4)
    assert refused(project(tmp_path, doc)) == [
        "voice line 'L1': word 'you' at 0.5s is out of order"
    ]


def test_profile_size_must_match_aspect(tmp_path: Path) -> None:
    doc = doc_with(profiles={"wide": {"aspect": "16:9", "width": 1080, "height": 1920, "fps": 30}})
    assert refused(project(tmp_path, doc)) == ["profile 'wide': 1080x1920 is not 16:9"]


def test_unknown_contract_major_is_refused(tmp_path: Path) -> None:
    assert refused(project(tmp_path, doc_with(contract="assets/v2"))) == [
        "unknown contract 'assets/v2', expected assets/v1"
    ]


def test_minor_of_v1_is_accepted(tmp_path: Path) -> None:
    assert (
        load(project(tmp_path, doc_with(contract="assets/v1.3"))).doc["contract"] == "assets/v1.3"
    )


def test_unknown_field_names_the_asset(tmp_path: Path) -> None:
    doc = doc_with()
    doc["heroes"][0]["rig"]["tail"] = [1, 2]
    (problem,) = refused(project(tmp_path, doc))
    assert problem.startswith("hero 'ann': rig: Additional properties are not allowed")


def test_asset_without_id_is_named_by_position(tmp_path: Path) -> None:
    doc = doc_with()
    del doc["sounds"][0]["id"]
    assert refused(project(tmp_path, doc)) == ["sound #1: 'id' is a required property"]


def test_all_problems_are_reported_together(tmp_path: Path) -> None:
    doc = doc_with()
    doc["heroes"][0]["commercial"] = False
    doc["sounds"][0]["audio"] = "../x.ogg"
    assert len(refused(project(tmp_path, doc))) == 2


def test_unreadable_yaml_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "assets.yaml"
    path.write_text("contract: [", encoding="utf-8")
    assert refused(path)[0].startswith("cannot read:")


def test_zero_aspect_is_refused(tmp_path: Path) -> None:
    doc = doc_with(profiles={"bad": {"aspect": "0:0", "width": 1080, "height": 1920, "fps": 30}})
    (problem,) = refused(project(tmp_path, doc))
    assert problem.startswith("profile 'bad': aspect: '0:0' does not match")


# --- assets/v1.4: music, fallback, generated files with sidecars (G02) ---

GEN_RIGHTS = {
    "source": "elevenlabs",
    "licence": "ElevenLabs Starter terms",
    "commercial": True,
    "ai_generated": True,
}


def sidecar_doc(wav: bytes, **changes: Any) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "contract": "gen/v1",
        "id": "thud",
        "kind": "sound",
        "source": "elevenlabs",
        "model": "eleven_text_to_sound_v3",
        "prompt": "a soft thud",
        "parameters": {"duration_s": 1.0, "loop": False},
        "plan": "starter",
        "date": "2026-12-10T10:00:00+00:00",
        "credits": 40,
        "sha256": hashlib.sha256(wav).hexdigest(),
        "licence": "ElevenLabs Starter terms",
        "commercial": True,
        "ai_generated": True,
    }
    doc.update(changes)
    return doc


def generated_project(tmp_path: Path, entry: dict[str, Any] | None = None, **side: Any) -> Path:
    """BASE plus a generated sound `thud` and music bed `bed`, each with a sidecar."""
    wav = b"RIFFwav"
    doc = doc_with(
        sounds=[
            *BASE["sounds"],
            {"id": "thud", "audio": "generated/sfx/thud.wav", "fallback": "creak", **GEN_RIGHTS},
        ],
        music=[{"id": "bed", "audio": "generated/music/bed.wav", "duck_db": -10, **GEN_RIGHTS}],
    )
    if entry:
        doc["sounds"][1].update(entry)
    path = project(tmp_path, doc)
    for rel, kind, name in (
        ("generated/sfx/thud", "sound", "thud"),
        ("generated/music/bed", "music", "bed"),
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f"{rel}.wav").write_bytes(wav)
        meta = sidecar_doc(wav, id=name, kind=kind, **(side if name == "thud" else {}))
        (tmp_path / f"{rel}.gen.json").write_text(json.dumps(meta), encoding="utf-8")
    return path


def test_v14_sample_validates() -> None:
    doc = load(SAMPLES / "assets-generated-9x16.yaml", check_files=False).doc
    assert doc["contract"] == "assets/v1.4"
    assert [m["id"] for m in doc["music"]] == ["bed"]


def test_generated_sound_and_music_with_sidecars_load(tmp_path: Path) -> None:
    assets = load(generated_project(tmp_path))
    assert list(assets.by_id("music")) == ["bed"]
    assert assets.by_id("sounds")["thud"]["fallback"] == "creak"


def test_older_contracts_still_load(tmp_path: Path) -> None:
    for minor in ("assets/v1", "assets/v1.1", "assets/v1.2", "assets/v1.3"):
        assert load(project(tmp_path, doc_with(contract=minor))).doc["contract"] == minor


def test_generated_file_without_sidecar_is_refused(tmp_path: Path) -> None:
    path = generated_project(tmp_path)
    (tmp_path / "generated/sfx/thud.gen.json").unlink()
    assert refused(path) == [
        "sound 'thud': generated file 'generated/sfx/thud.wav' has no sidecar 'thud.gen.json'"
    ]


def test_elevenlabs_source_outside_generated_folder_needs_a_sidecar(tmp_path: Path) -> None:
    path = generated_project(tmp_path, entry={"audio": "sounds/creak.ogg"})
    (tmp_path / "sounds/creak.gen.json").unlink(missing_ok=True)
    assert refused(path) == [
        "sound 'thud': generated file 'sounds/creak.ogg' has no sidecar 'creak.gen.json'"
    ]


def test_sidecar_backed_entry_saying_not_ai_is_refused(tmp_path: Path) -> None:
    path = generated_project(tmp_path, entry={"ai_generated": False})
    assert refused(path) == [
        "sound 'thud': ai_generated is false but 'generated/sfx/thud.wav' has a sidecar "
        "(generated file)"
    ]


def test_sidecar_with_ai_generated_false_is_refused(tmp_path: Path) -> None:
    problems = refused(generated_project(tmp_path, ai_generated=False))
    assert len(problems) == 1
    assert problems[0].startswith("sound 'thud': sidecar 'thud.gen.json': ai_generated: ")


def test_sidecar_hash_differing_from_the_wav_is_refused(tmp_path: Path) -> None:
    path = generated_project(tmp_path, sha256="0" * 64)
    assert refused(path) == ["sound 'thud': sidecar 'thud.gen.json' hash differs from 'thud.wav'"]


def test_sidecar_missing_a_field_is_refused(tmp_path: Path) -> None:
    path = generated_project(tmp_path)
    side = tmp_path / "generated/music/bed.gen.json"
    meta = json.loads(side.read_text(encoding="utf-8"))
    del meta["prompt"]
    side.write_text(json.dumps(meta), encoding="utf-8")
    assert refused(path) == ["music 'bed': sidecar 'bed.gen.json': 'prompt' is a required property"]


def test_unreadable_sidecar_is_refused(tmp_path: Path) -> None:
    path = generated_project(tmp_path)
    (tmp_path / "generated/sfx/thud.gen.json").write_text("{", encoding="utf-8")
    [problem] = refused(path)
    assert problem.startswith("sound 'thud': sidecar 'thud.gen.json' cannot be read")


def test_music_entry_without_licence_is_refused(tmp_path: Path) -> None:
    path = generated_project(tmp_path)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    del doc["music"][0]["licence"]
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    assert refused(path) == ["music 'bed': no licence"]


def test_music_levels_are_bounded(tmp_path: Path) -> None:
    doc = doc_with(
        music=[{"id": "bed", "audio": "sounds/creak.ogg", **RIGHTS, "ai_generated": False}]
    )
    doc["music"][0].update(duck_db=3)
    assert refused(project(tmp_path, doc)) == [
        "music 'bed': duck_db: 3 is greater than the maximum of 0"
    ]


def test_music_window_must_run_forward(tmp_path: Path) -> None:
    doc = doc_with(
        music=[{"id": "bed", "audio": "sounds/creak.ogg", **RIGHTS, "ai_generated": False}]
    )
    doc["music"][0].update(start_s=5, end_s=4)
    assert refused(project(tmp_path, doc)) == ["music 'bed': end_s must be after start_s"]


def test_fallback_must_name_another_sound(tmp_path: Path) -> None:
    doc = doc_with()
    doc["sounds"][0]["fallback"] = "creak"
    assert refused(project(tmp_path, doc)) == ["sound 'creak': fallback is the sound itself"]
    doc["sounds"][0]["fallback"] = "nope"
    assert refused(project(tmp_path, doc, files=False), check_files=False) == [
        "sound 'creak': fallback 'nope' is not a sound of the project"
    ]


# --- assets/v1.5: rig-driven parts, points, movements and layers (T12) ---

RIG_SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "assets-rig.yaml"


def rig_doc() -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(RIG_SAMPLE.read_text(encoding="utf-8"))
    return doc


def rig_project(tmp_path: Path, doc: dict[str, Any]) -> Path:
    """The rig sample's files in a temp folder, with `doc` as its YAML."""
    root = RIG_SAMPLE.parent
    for rel in (
        "heroes/rig-human.svg",
        *(f"scenes/layers/{n}.svg" for n in ("sky", "hills", "ground")),
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((root / rel).read_bytes())
    path = tmp_path / "assets.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return path


def test_rig_sample_loads_with_its_files() -> None:
    assets = load(RIG_SAMPLE)
    walker = assets.by_id("heroes")["walker"]
    assert walker["parts"][0] == "leg-back" and len(walker["moves"]["walk"]["phases"]) == 4
    assert [layer["depth"] for layer in assets.by_id("scenes")["meadow"]["layers"]] == [1, 0.6, 0]


def test_rig_sample_is_in_the_golden_set_untouched() -> None:
    # the old golden sample stays on its own contract
    assert load(RIG_SAMPLE.parent / "assets.yaml").doc["contract"] == "assets/v1.3"


def test_hero_without_rig_extras_loads_as_before(tmp_path: Path) -> None:
    assert (
        load(project(tmp_path, doc_with(contract="assets/v1.5"))).doc["contract"] == "assets/v1.5"
    )


def test_part_missing_from_the_svg_is_named(tmp_path: Path) -> None:
    doc = rig_doc()
    doc["heroes"][0]["parts"].append("tail")
    assert refused(rig_project(tmp_path, doc)) == [
        "hero 'walker': SVG 'heroes/rig-human.svg' lacks part ids tail"
    ]


def test_duplicate_part_id_is_refused(tmp_path: Path) -> None:
    doc = rig_doc()
    doc["heroes"][0]["parts"].append("body")
    assert "non-unique elements" in refused(rig_project(tmp_path, doc))[0]


def test_points_for_an_unlisted_part_are_refused(tmp_path: Path) -> None:
    doc = rig_doc()
    doc["heroes"][0]["rig"]["points"]["wing"] = {"pivot": [1, 2]}
    assert refused(rig_project(tmp_path, doc)) == [
        "hero 'walker': rig.points names 'wing', which is not a part of the hero"
    ]


def test_movement_turning_an_unlisted_part_is_refused(tmp_path: Path) -> None:
    doc = rig_doc()
    doc["heroes"][0]["moves"]["walk"]["phases"][0]["tail"] = 10
    assert refused(rig_project(tmp_path, doc)) == [
        "hero 'walker': move 'walk' turns 'tail', which is not a part of the hero"
    ]


def test_movement_needing_a_missing_pivot_is_refused(tmp_path: Path) -> None:
    doc = rig_doc()
    del doc["heroes"][0]["rig"]["points"]["leg-front"]["pivot"]
    assert refused(rig_project(tmp_path, doc)) == [
        "hero 'walker': move 'walk' turns 'leg-front' but rig.points.leg-front.pivot is missing"
    ]


def test_movement_turning_the_head_needs_the_neck(tmp_path: Path) -> None:
    doc = rig_doc()
    doc["heroes"][0]["moves"]["nod"] = {"cycle": 8, "phases": [{"head": 5}, {"head": -5}]}
    del doc["heroes"][0]["rig"]["neck"]
    assert any("neck" in p for p in refused(rig_project(tmp_path, doc)))


def test_movement_with_more_phases_than_frames_is_refused(tmp_path: Path) -> None:
    doc = rig_doc()
    doc["heroes"][0]["moves"]["walk"]["cycle"] = 3
    assert "4 phases need a cycle of at least 4" in refused(rig_project(tmp_path, doc))[0]


def test_movement_with_one_phase_is_refused(tmp_path: Path) -> None:
    doc = rig_doc()
    doc["heroes"][0]["moves"]["walk"]["phases"] = [{"lift": 1}]
    assert "move" in " ".join(refused(rig_project(tmp_path, doc)))


def test_layer_file_that_does_not_exist_is_named(tmp_path: Path) -> None:
    path = rig_project(tmp_path, rig_doc())
    (tmp_path / "scenes/layers/hills.svg").unlink()
    assert refused(path) == ["scene 'meadow': file 'scenes/layers/hills.svg' not found"]


def test_layers_without_depth_are_allowed(tmp_path: Path) -> None:
    doc = rig_doc()
    for layer in doc["scenes"][0]["layers"]:
        del layer["depth"]
    assert load(rig_project(tmp_path, doc)).doc["scenes"][0]["layers"][0] == {
        "image": "scenes/layers/sky.svg"
    }


def test_layers_with_depth_on_some_only_are_refused(tmp_path: Path) -> None:
    doc = rig_doc()
    del doc["scenes"][0]["layers"][1]["depth"]
    assert refused(rig_project(tmp_path, doc)) == [
        "scene 'meadow': layers: give depth on every layer or on none"
    ]


def test_layers_out_of_order_are_refused(tmp_path: Path) -> None:
    doc = rig_doc()
    doc["scenes"][0]["layers"].reverse()
    assert "back to front" in refused(rig_project(tmp_path, doc))[0]
