"""One explicit local spoken conversation turn for AION OS.

Flow: EMEET capture -> whisper.cpp -> durable local history -> loopback Ollama ->
Piper -> local playback -> durable local append. The capability is one-shot only,
accepts no caller-supplied commands/paths, and never contacts a non-loopback
reasoning endpoint.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from aion.durable.paths import resolve_durable_paths
from aion.local_intelligence import local_context_size, local_model_name, ollama_base_url
from aion.local_memory import LocalMemoryMessage, LocalMemoryRequest, handle_local_memory
from aion.local_voice import listen_once


DEFAULT_PIPER_VOICE = Path.home() / ".local/share/aion/piper/en_US-ryan-medium.onnx"
DEFAULT_PIPER_LENGTH_SCALE = 1.12
DEFAULT_PIPER_SENTENCE_SILENCE = 0.20
DEFAULT_VOICE_SESSION_ID = "aion-local-voice-primary"
VOICE_HISTORY_LIMIT = 6
MIN_VOICE_HISTORY_LIMIT = 2
MAX_VOICE_HISTORY_LIMIT = 12
DEFAULT_VOICE_CONTEXT = 2048
MIN_VOICE_CONTEXT = 1024
DEFAULT_VOICE_MAX_TOKENS = 96
MIN_VOICE_MAX_TOKENS = 32
MAX_VOICE_MAX_TOKENS = 256
VOICE_SYSTEM_PROMPT = (
    "You are AION, the owner's local OS intelligence. Speak briefly. "
    "Never invent live state, observations, or actions. Without a tool result, do not claim you checked, ran, found, or inspected anything. "
    "If fresh data is needed, offer the controlled check."
)
OLLAMA_TIMEOUT_SECONDS = 120
TTS_TIMEOUT_SECONDS = 90

SELF_CAPABILITY_PATTERNS = (
    re.compile(r"\bwhat (?:are|is) (?:your|their|aion(?: os)?(?:'s)?) capabilities\b", re.IGNORECASE),
    re.compile(r"\bwhat can you do\b", re.IGNORECASE),
    re.compile(r"\bwhat can aion(?: os)? do\b", re.IGNORECASE),
    re.compile(r"\bwhat are you capable of\b", re.IGNORECASE),
    re.compile(r"\bhow can you help me\b", re.IGNORECASE),
    re.compile(r"\btell me (?:about )?(?:your|their) capabilities\b", re.IGNORECASE),
)

NEXT_WORK_PATTERNS = (
    re.compile(r"\bwhat (?:project|projects|should|thing|things).{0,32}(?:work on|do) next\b", re.IGNORECASE),
    re.compile(r"\bwhat should we work on next\b", re.IGNORECASE),
    re.compile(r"\bwhat do you think we should work on next\b", re.IGNORECASE),
    re.compile(r"\bwhat(?:'s| is) next for (?:aion|the project|this project)\b", re.IGNORECASE),
)

UNVERIFIED_ACTION_PATTERNS = (
    re.compile(r"\bi(?:'ve| have)?\s+(?:checked|inspected|opened|searched|diagnosed|tested|reviewed|run|ran)\b", re.IGNORECASE),
    re.compile(r"\bi(?:'ve| have)?\s+been\s+(?:running|checking|inspecting|reviewing|testing|diagnosing)\b", re.IGNORECASE),
    re.compile(r"\b(?:after|from)\s+(?:checking|inspecting|reviewing|testing|running|diagnosing)\b", re.IGNORECASE),
    re.compile(r"\bit looks like there (?:is|are)\b", re.IGNORECASE),
    re.compile(r"\bwe(?:'ve| have) been working on\b", re.IGNORECASE),
    re.compile(r"\bour current (?:project|task|data|state|status)\b", re.IGNORECASE),
)

TRUTH_GUARD_REPLY = (
    "I haven't checked the live system or project state yet. "
    "I can inspect the AION project through controlled actions next and then give you a grounded recommendation."
)

NEXT_WORK_REPLY = (
    "I haven't inspected the live AION project state yet. "
    "I can check the repository status, tests, and current changes through controlled actions, then recommend the next priority."
)


def _local_mode() -> bool:
    return (os.getenv("AION_RUNTIME_MODE") or "").strip().lower() == "local"


def _loopback_ollama_url() -> str | None:
    value = ollama_base_url()
    try:
        parsed = urlparse(value)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"}:
        return None
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        return None
    return value.rstrip("/")


def _voice_model_name() -> str:
    configured = (os.getenv("AION_VOICE_MODEL") or "").strip()
    if configured and len(configured) <= 128 and not any(char in configured for char in "\r\n\x00"):
        return configured
    return local_model_name()


def _voice_session_id() -> str:
    value = (os.getenv("AION_VOICE_SESSION_ID") or DEFAULT_VOICE_SESSION_ID).strip()
    return value if len(value) >= 16 else DEFAULT_VOICE_SESSION_ID


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return min(max(value, minimum), maximum)


def _voice_history_limit() -> int:
    return _bounded_int(
        "AION_VOICE_HISTORY_MESSAGES",
        VOICE_HISTORY_LIMIT,
        MIN_VOICE_HISTORY_LIMIT,
        MAX_VOICE_HISTORY_LIMIT,
    )


def _voice_context_size() -> int:
    local_limit = max(MIN_VOICE_CONTEXT, local_context_size())
    default = min(DEFAULT_VOICE_CONTEXT, local_limit)
    return _bounded_int(
        "AION_VOICE_CONTEXT",
        default,
        MIN_VOICE_CONTEXT,
        local_limit,
    )


def _voice_max_tokens() -> int:
    return _bounded_int(
        "AION_VOICE_MAX_TOKENS",
        DEFAULT_VOICE_MAX_TOKENS,
        MIN_VOICE_MAX_TOKENS,
        MAX_VOICE_MAX_TOKENS,
    )


def _load_voice_history() -> tuple[list[dict[str, str]], str | None]:
    try:
        data = handle_local_memory(
            LocalMemoryRequest(action="load", client_session_id=_voice_session_id())
        )
    except Exception as exc:  # noqa: BLE001 - memory failure must not break voice
        return [], f"{type(exc).__name__}: {exc}"

    raw = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        return [], None

    history: list[dict[str, str]] = []
    for item in raw[-_voice_history_limit():]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            continue
        cleaned = content.strip()
        if cleaned:
            history.append({"role": role, "content": cleaned})
    return history, None


def _save_voice_turn(transcript: str, reply: str) -> tuple[bool, str | None]:
    try:
        handle_local_memory(
            LocalMemoryRequest(
                action="append",
                client_session_id=_voice_session_id(),
                messages=[
                    LocalMemoryMessage(role="user", content=transcript),
                    LocalMemoryMessage(role="assistant", content=reply),
                ],
                model=_voice_model_name(),
                runtime="ollama-local-voice",
            )
        )
    except Exception as exc:  # noqa: BLE001 - memory failure must not break voice
        return False, f"{type(exc).__name__}: {exc}"
    return True, None


def _piper_binary() -> str | None:
    configured = (os.getenv("AION_PIPER_BIN") or "").strip()
    if configured:
        return shutil.which(str(Path(configured).expanduser()))
    return shutil.which("piper") or shutil.which(str(Path(sys.executable).with_name("piper")))


def _piper_voice() -> Path:
    configured = (os.getenv("AION_PIPER_VOICE") or "").strip()
    return Path(configured).expanduser() if configured else DEFAULT_PIPER_VOICE


def _bounded_float(name: str, default: float, minimum: float, maximum: float) -> float:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return min(max(value, minimum), maximum)


def _piper_length_scale() -> float:
    return _bounded_float("AION_PIPER_LENGTH_SCALE", DEFAULT_PIPER_LENGTH_SCALE, 0.60, 2.00)


def _piper_sentence_silence() -> float:
    return _bounded_float(
        "AION_PIPER_SENTENCE_SILENCE",
        DEFAULT_PIPER_SENTENCE_SILENCE,
        0.0,
        1.0,
    )


def _media_root() -> Path:
    root = resolve_durable_paths().root / "media"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _playback_enabled() -> bool:
    raw = (os.getenv("AION_VOICE_PLAYBACK_ENABLED") or "true").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _is_self_capability_question(text: str) -> bool:
    cleaned = text.strip()
    return any(pattern.search(cleaned) for pattern in SELF_CAPABILITY_PATTERNS)


def _is_next_work_question(text: str) -> bool:
    cleaned = text.strip()
    return any(pattern.search(cleaned) for pattern in NEXT_WORK_PATTERNS)


def _capability_reply() -> str:
    return (
        "I'm AION, the operating intelligence for this local AION OS environment. "
        "I can reason locally, remember our conversations, hear you through the EMEET microphone, and answer aloud. "
        "I can inspect this computer and work with the AION project through controlled actions, including Git, tests, linting, and builds. "
        "I also have the owner-only Boardroom and a controlled Terminal workspace. "
        "I do not have unrestricted shell or root access, and vision, email, text messaging, and phone calling are not active yet."
    )


def _apply_truth_guard(reply: str) -> tuple[str, bool]:
    cleaned = reply.strip()
    if any(pattern.search(cleaned) for pattern in UNVERIFIED_ACTION_PATTERNS):
        return TRUTH_GUARD_REPLY, True
    return cleaned, False


def _wav_duration_ms(path: Path) -> int | None:
    try:
        with wave.open(str(path), "rb") as wav_file:
            rate = wav_file.getframerate()
            frames = wav_file.getnframes()
    except (OSError, EOFError, wave.Error):
        return None
    if rate <= 0:
        return None
    return round((frames / rate) * 1000)


def _ns_to_ms(value: Any) -> int | None:
    if not isinstance(value, int) or value < 0:
        return None
    return round(value / 1_000_000)


def reason_locally(text: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
    if not _local_mode():
        return {"ok": False, "kind": "voice-reasoning", "error": "Local runtime mode is required"}

    if _is_self_capability_question(text):
        return {
            "ok": True,
            "kind": "voice-reasoning",
            "reply": _capability_reply(),
            "model": "aion-local-self-model",
            "history_messages": len(history or []),
            "truth_guard_triggered": False,
            "network_required": False,
        }

    if _is_next_work_question(text):
        return {
            "ok": True,
            "kind": "voice-reasoning",
            "reply": NEXT_WORK_REPLY,
            "model": "aion-local-planning-guard",
            "history_messages": len(history or []),
            "truth_guard_triggered": False,
            "network_required": False,
        }

    base_url = _loopback_ollama_url()
    if not base_url:
        return {
            "ok": False,
            "kind": "voice-reasoning",
            "error": "Voice reasoning requires a loopback Ollama endpoint",
        }

    messages: list[dict[str, str]] = [{"role": "system", "content": VOICE_SYSTEM_PROMPT}]
    for message in history or []:
        role = message.get("role")
        content = message.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content.strip()})
    messages.append({"role": "user", "content": text})

    voice_context = _voice_context_size()
    max_tokens = _voice_max_tokens()
    voice_model = _voice_model_name()
    payload = {
        "model": voice_model,
        "messages": messages,
        "stream": False,
        "keep_alive": "30m",
        "options": {
            "num_ctx": voice_context,
            "num_predict": max_tokens,
            "temperature": 0.3,
        },
    }
    request = Request(
        f"{base_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=OLLAMA_TIMEOUT_SECONDS) as response:  # noqa: S310 - loopback enforced above
            data = json.load(response)
    except Exception as exc:  # noqa: BLE001 - voice turn must return a bounded failure
        return {"ok": False, "kind": "voice-reasoning", "error": f"{type(exc).__name__}: {exc}"}

    message = data.get("message") if isinstance(data, dict) else None
    reply = message.get("content") if isinstance(message, dict) else None
    if not isinstance(reply, str) or not reply.strip():
        return {"ok": False, "kind": "voice-reasoning", "error": "Ollama returned no reply"}

    grounded_reply, truth_guard_triggered = _apply_truth_guard(reply)
    ollama_timings = {
        "ollama_total": _ns_to_ms(data.get("total_duration")) if isinstance(data, dict) else None,
        "ollama_load": _ns_to_ms(data.get("load_duration")) if isinstance(data, dict) else None,
        "ollama_prompt_eval": _ns_to_ms(data.get("prompt_eval_duration")) if isinstance(data, dict) else None,
        "ollama_eval": _ns_to_ms(data.get("eval_duration")) if isinstance(data, dict) else None,
    }

    return {
        "ok": True,
        "kind": "voice-reasoning",
        "reply": grounded_reply,
        "model": voice_model,
        "history_messages": len(history or []),
        "voice_context": voice_context,
        "max_tokens": max_tokens,
        "truth_guard_triggered": truth_guard_triggered,
        "ollama_timings_ms": {key: value for key, value in ollama_timings.items() if value is not None},
        "network_required": False,
    }


def synthesize_reply(text: str) -> dict[str, Any]:
    piper = _piper_binary()
    if not piper:
        return {"ok": False, "kind": "text-to-speech", "error": "piper is unavailable"}

    voice = _piper_voice()
    config = Path(f"{voice}.json")
    if not voice.is_file() or not config.is_file():
        return {
            "ok": False,
            "kind": "text-to-speech",
            "error": f"Piper voice is missing: {voice}",
            "voice": str(voice),
        }

    length_scale = _piper_length_scale()
    sentence_silence = _piper_sentence_silence()
    output = _media_root() / "latest-aion-reply.wav"
    output.unlink(missing_ok=True)
    try:
        completed = subprocess.run(
            (
                piper,
                "-m",
                str(voice),
                "-f",
                str(output),
                "--length-scale",
                str(length_scale),
                "--sentence-silence",
                str(sentence_silence),
                "--",
                text,
            ),
            capture_output=True,
            text=True,
            timeout=TTS_TIMEOUT_SECONDS,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "kind": "text-to-speech", "error": str(exc)}

    if completed.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        return {
            "ok": False,
            "kind": "text-to-speech",
            "error": completed.stderr.strip() or "Piper synthesis failed",
        }

    return {
        "ok": True,
        "kind": "text-to-speech",
        "voice": str(voice),
        "path": str(output),
        "bytes": output.stat().st_size,
        "duration_ms": _wav_duration_ms(output),
        "length_scale": length_scale,
        "sentence_silence": sentence_silence,
        "network_required": False,
    }


def play_reply(path: Path) -> dict[str, Any]:
    """Start local playback without blocking the voice API until speech ends."""
    if not _playback_enabled():
        return {"ok": True, "kind": "voice-playback", "played": False, "disabled": True}

    ffplay = shutil.which("ffplay")
    if not ffplay:
        return {"ok": True, "kind": "voice-playback", "played": False, "error": "ffplay is unavailable"}

    try:
        process = subprocess.Popen(  # noqa: S603 - fixed executable/argv, no shell
            (ffplay, "-nodisp", "-autoexit", "-loglevel", "error", str(path)),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        threading.Thread(
            target=process.wait,
            name="aion-voice-playback-reaper",
            daemon=True,
        ).start()
    except OSError as exc:
        return {"ok": True, "kind": "voice-playback", "played": False, "error": str(exc)}

    return {
        "ok": True,
        "kind": "voice-playback",
        "played": True,
        "pid": process.pid,
        "error": None,
    }


def voice_turn() -> dict[str, Any]:
    started = time.perf_counter()
    heard = listen_once()
    listened_at = time.perf_counter()
    if not heard.get("ok"):
        return heard

    transcript = str(heard.get("transcript") or "").strip()
    if not transcript:
        return {"ok": False, "kind": "voice-turn", "error": "No speech was transcribed", "listen": heard}

    history, memory_load_error = _load_voice_history()
    memory_loaded_at = time.perf_counter()
    reasoned = reason_locally(transcript, history)
    reasoned_at = time.perf_counter()
    if not reasoned.get("ok"):
        return {**reasoned, "transcript": transcript, "memory_load_error": memory_load_error}

    reply = str(reasoned["reply"])
    memory_saved, memory_save_error = _save_voice_turn(transcript, reply)
    memory_saved_at = time.perf_counter()

    spoken = synthesize_reply(reply)
    synthesized_at = time.perf_counter()
    if not spoken.get("ok"):
        return {
            **spoken,
            "kind": "voice-turn",
            "transcript": transcript,
            "reply": reply,
            "reasoning_model": reasoned.get("model"),
            "memory_session_id": _voice_session_id(),
            "history_messages": len(history),
            "memory_saved": memory_saved,
            "memory_load_error": memory_load_error,
            "memory_save_error": memory_save_error,
        }

    playback = play_reply(Path(str(spoken["path"])))
    playback_started_at = time.perf_counter()
    listen_timings = heard.get("timings_ms") if isinstance(heard.get("timings_ms"), dict) else {}
    ollama_timings = reasoned.get("ollama_timings_ms") if isinstance(reasoned.get("ollama_timings_ms"), dict) else {}
    return {
        "ok": True,
        "kind": "voice-turn",
        "transcript": transcript,
        "reply": reply,
        "reasoning_model": reasoned.get("model"),
        "reasoning_context": reasoned.get("voice_context"),
        "reasoning_max_tokens": reasoned.get("max_tokens"),
        "truth_guard_triggered": reasoned.get("truth_guard_triggered", False),
        "memory_session_id": _voice_session_id(),
        "history_messages": len(history),
        "memory_saved": memory_saved,
        "memory_load_error": memory_load_error,
        "memory_save_error": memory_save_error,
        "tts_voice": spoken.get("voice"),
        "tts_length_scale": spoken.get("length_scale"),
        "tts_sentence_silence": spoken.get("sentence_silence"),
        "audio_path": spoken.get("path"),
        "audio_duration_ms": spoken.get("duration_ms"),
        "played": playback.get("played", False),
        "playback_pid": playback.get("pid"),
        "playback_error": playback.get("error"),
        "timings_ms": {
            **listen_timings,
            **ollama_timings,
            "memory_load": round((memory_loaded_at - listened_at) * 1000),
            "reasoning": round((reasoned_at - memory_loaded_at) * 1000),
            "memory_save": round((memory_saved_at - reasoned_at) * 1000),
            "tts": round((synthesized_at - memory_saved_at) * 1000),
            "playback_start": round((playback_started_at - synthesized_at) * 1000),
            "turn_to_playback": round((playback_started_at - started) * 1000),
        },
        "network_required": False,
        "continuous_listening": False,
    }


def main() -> int:
    payload = voice_turn()
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
