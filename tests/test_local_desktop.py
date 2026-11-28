from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "open_local_desktop.py"
SPEC = importlib.util.spec_from_file_location("open_local_desktop", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.path.insert(0, str(SCRIPT.parent))
try:
    SPEC.loader.exec_module(MODULE)
finally:
    sys.path.pop(0)


def test_configured_port_stays_on_loopback() -> None:
    assert MODULE.local_origin({"PORT": "3012"}, "PORT", 3001) == "http://127.0.0.1:3012"
    assert MODULE.local_origin({}, "PORT", 3001) == "http://127.0.0.1:3001"
    for invalid in ("0", "65536", "8000@remote.test"):
        with pytest.raises(RuntimeError, match="valid TCP port"):
            MODULE.local_origin({"PORT": invalid}, "PORT", 3001)


def test_wait_for_rejects_unrelated_listener(monkeypatch) -> None:
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _limit):
            return b'{"authenticated": false}'

    monkeypatch.setattr(MODULE, "build_opener", lambda *_args: type("Opener", (), {"open": lambda *_args, **_kwargs: Response()})())
    clock = iter((0, 0, 2))
    monkeypatch.setattr(MODULE.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(MODULE.time, "sleep", lambda _interval: None)

    with pytest.raises(RuntimeError, match="did not become ready"):
        MODULE.wait_for("http://127.0.0.1:3001", {"authenticated": True}, "Desktop", timeout=1)
