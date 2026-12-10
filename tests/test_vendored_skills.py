"""Vendored ElevenLabs skills (G01): exactly the pinned files, text only, nothing executable.

The skills are reference text for agents. A test fails if another skill of the upstream
repository, an extra file or an executable file appears under `agents/skills/`, or if a
pinned file differs from commit 19f67eb4 of elevenlabs/skills.
"""

import hashlib
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "agents" / "skills"
COMMIT = "19f67eb4da5a6f66466f2f57baf01909d137241f"

# SHA-256 of each file at the pinned commit, relative to agents/skills/.
PINNED = {
    "LICENSE": "4ab5e9af2296f748eefa6c0696667f83aa9c0edda7b6972785966b60644b3da6",
    "music/SKILL.md": "7d868f6f5a09131c11bbeccf9142cbb3cbdc27b5c47cd788c57cb5f35392763d",
    "music/references/api_reference.md": (
        "98ea9a58aa989a1812747283ef16b629d5af434e301f0c8040b4b9b010075861"
    ),
    "music/references/installation.md": (
        "bc434123987153fc0eb96409f503cee37c84b53a6ae95873ae85b368b2986bb9"
    ),
    "sound-effects/SKILL.md": "c26a5828ad2176d5e9cb9f8e428d45654834510b6150c78bf2b12b2909292ccd",
    "sound-effects/references/installation.md": (
        "40e28b7366308d7e22130b4688d1b9194b31567563e6cf0ecf6cd8cc5d957f0e"
    ),
}
TEXT_SUFFIXES = {".md", ""}  # LICENSE has no suffix


def files() -> list[Path]:
    return sorted(p for p in SKILLS.rglob("*") if p.is_file())


def rel(p: Path) -> str:
    return p.relative_to(SKILLS).as_posix()


def test_exactly_the_pinned_files() -> None:
    assert [rel(p) for p in files()] == sorted(PINNED)


def test_other_skills_of_the_repository_are_absent() -> None:
    dirs = {p.name for p in SKILLS.iterdir() if p.is_dir()}
    assert dirs == {"music", "sound-effects"}


def test_files_match_the_pinned_commit() -> None:
    bad = [rel(p) for p in files() if hashlib.sha256(p.read_bytes()).hexdigest() != PINNED[rel(p)]]
    assert not bad, f"differ from elevenlabs/skills@{COMMIT[:8]}: {bad}"


def test_nothing_is_executable_or_a_script() -> None:
    for p in files():
        assert not p.stat().st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH), rel(p)
        assert not p.is_symlink(), rel(p)
        assert p.suffix in TEXT_SUFFIXES, f"{rel(p)}: not a text file"


def test_notice_lists_the_commit() -> None:
    assert COMMIT in (ROOT / "NOTICE").read_text(encoding="utf-8")
