#!/usr/bin/env python3
"""Passively assess whether this checkout is ready for local daily use."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
VENV_PYTHON = ROOT / ".venv/bin/python"
REQUIRED_PYTHON_MODULES = ("fastapi", "httpx", "mcp", "dotenv")
REQUIRED_NODE_FILES = ("package.json", "node_modules")
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
RUNTIME_PORT = 8000
BOARDROOM_PORT = 3001
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
CONFIG_LINE = re.compile(r"(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)")
CONFIG_KEYS = frozenset({
    "AION_AUDIO_CAPTURE_ENABLED",
    "AION_WHISPER_BIN",
    "AION_WHISPER_MODEL",
    "AION_PIPER_BIN",
    "AION_PIPER_VOICE",
    "AION_VOICE_MODEL",
    "AION_LOCAL_MODEL",
    "AION_OWNER_TOKEN",
    "AION_RUNTIME_MODE",
})
VOICE_FILES = (
    Path.home() / ".local/bin/whisper-cli",
    Path.home() / ".local/share/aion/whisper.cpp/models/ggml-tiny.en.bin",
    Path.home() / ".local/share/aion/piper/en_US-ryan-medium.onnx",
    Path.home() / ".local/share/aion/piper/en_US-ryan-medium.onnx.json",
)
VOICE_TOOLS = ("ffmpeg", "ffplay", "piper")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _check(
    name: str,
    status: str,
    detail: str,
    next_step: str,
    scope: str = "startup",
) -> dict[str, str]:
    return {
        "name": name,
        "status": status,
        "detail": detail,
        "next_step": next_step,
        "scope": scope,
    }


def _port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        try:
            listener.bind(("127.0.0.1", port))
        except (OSError, subprocess.TimeoutExpired):
            return False
    return True


def _config(path: Path) -> tuple[dict[str, str], str]:
    if not path.is_file():
        return {}, "missing"
    try:
        contents = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {}, "unreadable"

    values: dict[str, str] = {}
    for line in contents.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = CONFIG_LINE.fullmatch(stripped)
        if not match:
            return {}, "malformed"
        key, value = match.groups()
        if key not in CONFIG_KEYS:
            continue
        value = value.strip()
        if value[:1] in {"'", '"'}:
            if len(value) < 2 or value[-1] != value[0]:
                return {}, "malformed"
            value = value[1:-1]
        values[key] = value
    return values, "ok"


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        match = CONFIG_LINE.fullmatch(raw_line.strip())
        if not match:
            continue
        key, value = match.groups()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def _configured(values: dict[str, str], name: str) -> bool:
    return bool(values.get(name, "").strip())


def _loopback_json(url: str, timeout: float) -> dict[str, Any] | None:
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in LOOPBACK_HOSTS:
        return None
    try:
        with build_opener(_NoRedirect).open(url, timeout=timeout) as response:
            payload = json.load(response)
    except (HTTPError, OSError, URLError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _ollama_models() -> set[str] | None:
    payload = _loopback_json(OLLAMA_TAGS_URL, timeout=2)
    if payload is None:
        return None
    models = payload.get("models") if isinstance(payload, dict) else None
    return {
        str(item.get("name"))
        for item in models
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    } if isinstance(models, list) else set()


def _port_occupant(port: int) -> str:
    if _port_available(port):
        return "available"
    if port == RUNTIME_PORT:
        health = _loopback_json("http://127.0.0.1:8000/health", timeout=1)
        if health and health.get("status") == "ok" and health.get("runtime") == "agent-v1":
            return "aion"
    if port == BOARDROOM_PORT:
        session = _loopback_json("http://127.0.0.1:3001/api/aion/owner-session", timeout=1)
        if (
            session
            and isinstance(session.get("configured"), bool)
            and isinstance(session.get("authenticated"), bool)
        ):
            return "aion"
    return "unknown"


def _emeet_source() -> bool | None:
    pactl = shutil.which("pactl")
    if not pactl:
        return None
    try:
        completed = subprocess.run(
            (pactl, "list", "short", "sources"),
            capture_output=True, text=True, timeout=3, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.returncode == 0 and "emeet_smartcam_c950" in completed.stdout.lower()


def collect(root: Path = ROOT) -> dict[str, Any]:
    env, env_status = _config(root / ".env")
    local_env, local_env_status = _config(root / ".env.local")
    checks: list[dict[str, str]] = []
    checks.append(_check(
        "python-venv", "ok" if VENV_PYTHON.is_file() else "missing",
        ".venv/bin/python is present." if VENV_PYTHON.is_file() else ".venv/bin/python is missing.",
        "Create the virtual environment and install requirements with the documented setup." if not VENV_PYTHON.is_file() else "Use .venv/bin/python for runtime and checks.",
    ))
    missing_modules = list(REQUIRED_PYTHON_MODULES)
    if VENV_PYTHON.is_file():
        try:
            completed = subprocess.run(
                (str(VENV_PYTHON), "-c", "import fastapi, httpx, mcp, dotenv"),
                capture_output=True, text=True, timeout=10, check=False,
            )
            if completed.returncode == 0:
                missing_modules = []
        except (OSError, subprocess.TimeoutExpired):
            pass
    checks.append(_check(
        "python-dependencies", "ok" if not missing_modules else "missing",
        "Required Python modules are importable." if not missing_modules else "One or more required Python modules are unavailable.",
        "Run .venv/bin/pip install -r requirements.txt after reviewing dependency changes." if missing_modules else "No action required.",
    ))
    missing_node = [name for name in REQUIRED_NODE_FILES if not (root / name).exists()]
    checks.append(_check(
        "node-dependencies", "ok" if shutil.which("node") and not missing_node else "missing",
        "Node and local frontend dependencies are available." if not missing_node and shutil.which("node") else "Node or node_modules is unavailable.",
        "Run npm ci after reviewing the lockfile." if missing_node or not shutil.which("node") else "No action required.",
    ))
    for label, port in (("runtime-port", RUNTIME_PORT), ("boardroom-port", BOARDROOM_PORT)):
        occupant = _port_occupant(port)
        checks.append(_check(
            label, "ok" if occupant == "available" else f"occupied-{occupant}",
            f"Loopback port {port} is available." if occupant == "available" else (
                f"Loopback port {port} is occupied by a verified AION runtime."
                if occupant == "aion"
                else f"Loopback port {port} is occupied by an unknown listener."
            ),
            "No action required." if occupant == "available" else "Use another port or stop only a service you own.",
        ))
    local_mode = env.get("AION_RUNTIME_MODE", "").strip().lower() == "local"
    configuration_available = env_status == "ok" and local_env_status == "ok"
    checks.append(_check(
        "runtime-configuration",
        "ok" if configuration_available and local_mode and _configured(env, "AION_OWNER_TOKEN") and _configured(local_env, "AION_OWNER_TOKEN") else "incomplete",
        "Local mode and owner-token presence are configured." if configuration_available and local_mode and _configured(env, "AION_OWNER_TOKEN") and _configured(local_env, "AION_OWNER_TOKEN") else (
            "One or both local configuration files are unavailable or malformed."
            if not configuration_available
            else "Local mode or owner-token presence is not configured in both local environment files."
        ),
        "Set matching owner tokens privately in .env and .env.local and enable AION_RUNTIME_MODE=local when ready.",
    ))
    selected_model = (
        local_env.get("AION_LOCAL_MODEL")
        or env.get("AION_LOCAL_MODEL")
        or "aion:latest"
    ).strip()
    models = _ollama_models()
    if models is None:
        checks.append(_check("ollama", "unavailable", "Ollama did not answer on loopback.", "Start Ollama and verify http://127.0.0.1:11434/api/tags."))
    elif selected_model not in models:
        checks.append(_check("ollama", "missing", f"Ollama is reachable but {selected_model} is not installed.", "Install the selected local model before starting AION."))
    else:
        checks.append(_check("ollama", "ok", f"Loopback Ollama and {selected_model} are available.", "No action required."))
    missing_voice = []
    for index, path in enumerate(VOICE_FILES):
        key = ("AION_WHISPER_BIN", "AION_WHISPER_MODEL", "AION_PIPER_VOICE", "AION_PIPER_VOICE")[index]
        override = env.get(key, "").strip()
        if override:
            path = Path(override).expanduser()
            if index == 3:
                path = Path(f"{path}.json")
        available = path.is_file()
        if index == 0:
            available = bool(shutil.which(str(path)) or (not override and shutil.which("whisper-cli")))
        if not available:
            missing_voice.append("Piper voice JSON configuration" if index == 3 else key)
    for tool in VOICE_TOOLS:
        configured_piper = env.get("AION_PIPER_BIN", "").strip()
        if tool == "piper" and configured_piper:
            available = shutil.which(str(Path(configured_piper).expanduser()))
        else:
            available = shutil.which(tool) or (tool == "piper" and shutil.which(str(VENV_PYTHON.with_name("piper"))))
        if not available:
            missing_voice.append(f"{tool} executable")
    voice_model = env.get("AION_VOICE_MODEL") or selected_model
    if models is None:
        missing_voice.append("loopback Ollama")
    elif voice_model not in models:
        missing_voice.append(f"Ollama model {voice_model}")
    capture_enabled = local_mode and env.get("AION_AUDIO_CAPTURE_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}
    owner_configured = configuration_available and _configured(env, "AION_OWNER_TOKEN") and _configured(local_env, "AION_OWNER_TOKEN")
    if not capture_enabled:
        missing_voice.append("AION_AUDIO_CAPTURE_ENABLED")
    if not owner_configured:
        missing_voice.append("owner authorization")
    emeet = _emeet_source()
    checks.append(_check(
        "emeet-input", "ok" if emeet is True else "unavailable",
        "EMEET input is listed without opening the microphone." if emeet is True else "EMEET input was not found or PulseAudio/PipeWire listing is unavailable.",
        "Connect the EMEET device and confirm pactl lists its source." if emeet is not True else "No action required.",
        "voice",
    ))
    checks.append(_check(
        "voice-prerequisites", "ok" if not missing_voice else "incomplete",
        "The owner-authorized voice flow is configured for an explicit one-shot test." if not missing_voice else f"Missing or unavailable: {', '.join(missing_voice)}.",
        "Install/configure the required voice tools and models, then enable capture only before an explicit owner-initiated test.",
        "voice",
    ))
    local_ready = all(
        item["status"] == "ok"
        or (item["name"] in {"runtime-port", "boardroom-port"} and item["status"] == "occupied-aion")
        for item in checks
        if item["scope"] == "startup"
    )
    voice_ready = all(item["status"] == "ok" for item in checks if item["scope"] == "voice")
    return {
        "ok": local_ready,
        "local_ready": local_ready,
        "voice_ready": voice_ready,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = collect()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"Local startup readiness: {'READY' if report['local_ready'] else 'NOT READY'}; "
            f"voice: {'READY' if report['voice_ready'] else 'UNAVAILABLE'}."
        )
        for item in report["checks"]:
            print(f"{item['status'].upper():11} {item['name']}: {item['detail']} Next: {item['next_step']}")
    return 0 if report["local_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
