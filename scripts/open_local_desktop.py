#!/usr/bin/env python3
"""Start the Linux desktop services and open the local conversation."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from preflight_local import parse_env_file

ROOT = Path(__file__).resolve().parents[1]
UNITS = ("aion-runtime.service", "aion-boardroom.service")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def local_origin(settings: dict[str, str], key: str, default: int) -> str:
    try:
        port = int(settings.get(key, str(default)))
        if 0 < port <= 65535:
            return f"http://127.0.0.1:{port}"
    except ValueError:
        pass
    raise RuntimeError(f"{key} must be a valid TCP port.")


def wait_for(url: str, expected: dict, description: str, timeout: float = 45) -> None:
    opener = build_opener(ProxyHandler({}), NoRedirect)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with opener.open(url, timeout=2) as response:
                payload = json.loads(response.read(32_768))
            if isinstance(payload, dict) and all(payload.get(key) == value for key, value in expected.items()):
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.4)
    raise RuntimeError(f"{description} did not become ready at {url}. Check the AION user-service logs.")


def launch(open_window: bool) -> None:
    runtime_settings = parse_env_file(ROOT / ".env")
    frontend_settings = {**runtime_settings, **parse_env_file(ROOT / ".env.local")}
    runtime = local_origin(runtime_settings, "APP_PORT", 8000)
    frontend = local_origin(frontend_settings, "AION_DESKTOP_PORT", 3001)
    systemctl = shutil.which("systemctl")
    opener = shutil.which("xdg-open")
    if not systemctl:
        raise RuntimeError("systemctl is required for the AION user services.")
    if open_window and not opener:
        raise RuntimeError("xdg-open and a default web browser are required to open AION.")
    if not (ROOT / ".venv/bin/python").is_file():
        raise RuntimeError("The AION Python environment is missing (.venv/bin/python).")
    if not (ROOT / ".next/BUILD_ID").is_file():
        raise RuntimeError("The AION frontend build is missing. Run npm run build from the checkout.")

    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "aion"
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (state / "launch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        process = subprocess.run(
            [systemctl, "--user", "start", *UNITS], capture_output=True, text=True, timeout=45,
        )
        if process.returncode:
            raise RuntimeError(process.stderr.strip() or "Could not start the AION user services.")
        wait_for(f"{runtime}/health", {"status": "ok", "runtime": "agent-v1"}, "FastAPI")
        wait_for(
            f"{frontend}/api/aion/owner-session",
            {"authenticated": True, "desktop": True},
            "Local desktop frontend",
        )
        if open_window:
            subprocess.run([opener, frontend], check=True, timeout=20)
        print(f"AION OS is ready at {frontend}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Start services and check readiness without opening a window")
    parser.add_argument("--menu", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        launch(not args.check)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        message = f"AION OS could not open. {error}"
        print(message, file=sys.stderr)
        if args.menu and (zenity := shutil.which("zenity")):
            subprocess.run([zenity, "--error", "--title=AION OS", "--text", message], check=False)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
