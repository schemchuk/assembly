"""No test reaches the network (spec AC 16): a connection to anything but this machine
fails the test at once, even when the code under test would swallow an ordinary error."""

import json
import socket
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest


class NetworkBlocked(BaseException):  # not Exception: `except Exception` cannot hide it
    """A test tried to reach the network."""


def local(host: Any) -> bool:
    return host in ("localhost", "127.0.0.1", "::1", "") or str(host).startswith("127.")


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    real_connect = socket.socket.connect
    real_lookup = socket.getaddrinfo

    def connect(self: socket.socket, address: Any) -> None:
        if self.family != socket.AF_UNIX and not local(address[0]):
            raise NetworkBlocked(f"network call to {address[0]} in a test")
        real_connect(self, address)

    def lookup(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not local(host):
            raise NetworkBlocked(f"network lookup of {host} in a test")
        return real_lookup(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    yield


@pytest.fixture(autouse=True)
def quota_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Every test has a fresh ``eleven-quota/v1`` file (never the producer's real one) that
    gives the test's own folder plenty of credits. Tests of the quota write their own."""
    path = tmp_path.parent / f"{tmp_path.name}-quota.json"
    write_quota(path, {"test": {"root": str(tmp_path), "left": 1e9}})
    monkeypatch.setenv("ASSEMBLY_ELEVEN_QUOTA", str(path))
    return path


def write_quota(
    path: Path,
    projects: dict[str, dict[str, Any]],
    *,
    updated: datetime | None = None,
    account_left: Any = 1e9,
) -> Path:
    """An ``eleven-quota/v1`` file as the producer writes it."""
    doc = {
        "contract": "eleven-quota/v1",
        "updated": (updated or datetime.now(UTC)).isoformat(timespec="seconds"),
        "period_start": "2026-12-10T06:54:26+00:00",
        "period_end": "2027-01-10T06:54:26+00:00",
        "account_left": account_left,
        "projects": {
            name: {"quota": 0.0, "used": 0.0, "first": False, **item}
            for name, item in projects.items()
        },
    }
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path
