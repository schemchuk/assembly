"""Repo hygiene (spec AC 6): the public repo holds craft only, no consumer's assets.

Fails on a media file outside the folders made for generic samples, and on any id from
the deny list of known consumers' heroes, worlds and casts.
"""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DENY_FILE = Path(__file__).with_name("hygiene_deny.txt")

# Generic sample assets made for this repo (ADR 009) and the golden frames rendered from them.
MEDIA_ALLOWED = ("samples/", "tests/golden/", "tests/fixtures/")
MEDIA_SUFFIXES = frozenset(
    ".mp4 .mov .webm .mkv .avi .m4v .gif "
    ".wav .mp3 .ogg .oga .flac .m4a .aac .opus "
    ".png .jpg .jpeg .webp .avif .bmp .tif .tiff .svg .psd".split()
)


def load_deny(path: Path = DENY_FILE) -> list[str]:
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def deny_pattern(ids: list[str]) -> re.Pattern[str]:
    """Whole words, case ignored; `_`, `-` and `.` separate words, so ids in names match."""
    words = "|".join(re.escape(i) for i in ids)
    return re.compile(rf"(?<![^\W_])(?:{words})(?![^\W_])", re.IGNORECASE)


def repo_files(root: Path) -> list[str]:
    """Tracked files plus untracked ones git does not ignore, relative to root."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [f for f in out.split("\0") if f and (root / f).is_file()]


def scan(root: Path, files: list[str], deny: list[str]) -> list[str]:
    """Return one problem per offending file; empty when the tree is clean."""
    pattern = deny_pattern(deny)
    skip = {DENY_FILE.relative_to(ROOT).as_posix()}
    problems = []
    for rel in sorted(files):
        if rel in skip:
            continue
        if Path(rel).suffix.lower() in MEDIA_SUFFIXES and not rel.startswith(MEDIA_ALLOWED):
            problems.append(f"{rel}: media file outside {', '.join(MEDIA_ALLOWED)}")
            continue
        try:
            text = (root / rel).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary, not media: no names to read
        hit = pattern.search(rel) or pattern.search(text)
        if hit:
            problems.append(f"{rel}: consumer id {hit.group(0)!r}")
    return problems


def plant(root: Path, rel: str, content: str | bytes) -> list[str]:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]


def test_repo_tree_is_clean() -> None:
    assert scan(ROOT, repo_files(ROOT), load_deny()) == []


def test_deny_list_is_not_empty() -> None:
    assert len(load_deny()) >= 10


def test_planted_video_fails(tmp_path: Path) -> None:
    files = plant(tmp_path, "engines/remotion/public/reel.mp4", b"\x00\x00\x00\x18ftypmp42")
    assert scan(tmp_path, files, load_deny()) == [
        "engines/remotion/public/reel.mp4: media file outside "
        "samples/, tests/golden/, tests/fixtures/"
    ]


def test_media_in_samples_passes(tmp_path: Path) -> None:
    files = plant(tmp_path, "samples/hero.svg", "<svg/>")
    files = plant(tmp_path, "tests/golden/idle.png", b"\x89PNG")
    files = plant(tmp_path, "tests/fixtures/elevenlabs/a.mp3", b"ID3")
    assert scan(tmp_path, files, load_deny()) == []


# The planted ids are taken from the deny list, so this file names no consumer itself.
DENY = load_deny()
LATIN = next(i for i in DENY if i.isascii())
CYRILLIC = next(i for i in DENY if not i.isascii())


def test_planted_hero_id_fails(tmp_path: Path) -> None:
    files = plant(tmp_path, "src/cast.py", f'HERO = "{LATIN.title()}"\n')
    assert scan(tmp_path, files, DENY) == [f"src/cast.py: consumer id {LATIN.title()!r}"]


def test_planted_cyrillic_id_fails(tmp_path: Path) -> None:
    files = plant(tmp_path, "docs/notes.md", f"About {CYRILLIC}.\n")
    assert scan(tmp_path, files, DENY) == [f"docs/notes.md: consumer id {CYRILLIC!r}"]


def test_id_in_file_name_fails(tmp_path: Path) -> None:
    files = plant(tmp_path, f"src/{LATIN}_rig.py", "x = 1\n")
    assert scan(tmp_path, files, DENY) == [f"src/{LATIN}_rig.py: consumer id {LATIN!r}"]


def test_id_inside_a_longer_word_passes(tmp_path: Path) -> None:
    files = plant(tmp_path, "src/a.py", f"x{LATIN} = '{LATIN}ko'\n")
    assert scan(tmp_path, files, DENY) == []
