"""T19: a render run removes the Remotion webpack bundle it made in the temp dir."""

import glob
import tempfile
from pathlib import Path

import pytest

from assembly import engine, golden


@pytest.mark.skipif(engine.not_ready() is not None, reason="engine not installed (assembly setup)")
def test_a_still_run_leaves_no_bundle_behind(tmp_path: Path) -> None:
    pattern = str(Path(tempfile.gettempdir()) / "remotion-webpack-bundle-*")
    before = set(glob.glob(pattern))
    golden.render_frames(tmp_path, {"idle": 20})
    assert set(glob.glob(pattern)) - before == set()
