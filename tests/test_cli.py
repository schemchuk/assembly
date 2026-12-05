import subprocess

import pytest

from assembly import __version__
from assembly.cli import main


def test_version_flag_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"assembly {__version__}"


def test_console_script_prints_version() -> None:
    out = subprocess.run(["assembly", "--version"], check=True, capture_output=True, text=True)
    assert out.stdout.strip() == f"assembly {__version__}"


def test_no_arguments_exits_zero() -> None:
    assert main([]) == 0
