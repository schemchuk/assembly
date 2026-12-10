"""No test reaches the network (spec AC 16): a connection to anything but this machine
fails the test at once, even when the code under test would swallow an ordinary error."""

import socket
from collections.abc import Iterator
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
