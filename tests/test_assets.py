"""`assets/v1` loader (T02): samples validate; every refusal names the asset."""

import copy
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
    assert assets.doc["contract"] == "assets/v1"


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
