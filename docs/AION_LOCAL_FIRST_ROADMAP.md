# AION Local-First Roadmap

**Evidence date:** 2026-11-20
**Current branch:** `feat/aion-local-intelligence`
**Current classification:** Linux application stack; not a bootable operating system.

## Verified current state

| Area | Status | Evidence and limitation |
|---|---|---|
| FastAPI runtime | **Implemented, tested, live-verified** | `run.py` serves loopback FastAPI on port 8000. `/health` and `/runtime/status` returned 200 during this assessment. |
| Next.js interface | **Implemented, tested, live-verified on port 3001** | `app/` and `components/` contain the conversation and Boardroom surfaces. Port 3000 remains occupied by an unrelated Uvicorn service and was not stopped. |
| Local reasoning | **Implemented, tested, partially live-verified** | The full route sent a private-content-free 3,734-3,747 byte Ollama request. `aion:latest` did not return within the configured 120-second timeout, including a minimal direct probe; its 2.0 GB model runner reached about 2.6 GB RSS and 100% CPU on this 4-core host. `llama3.2:1b-instruct-q4_K_M` returned three consecutive full-route turns in 23.7s cold, 5.1s warm, and 18.5s, using 1024 context and 128 output tokens. The configured/default model remains `aion:latest`; no private configuration was silently changed. Local responses send bounded `num_predict` and now distinguish timeout failures from provider-unavailable failures. |
| Conversation memory | **Implemented, tested, live-verified** | Local SQLite conversation and explicit fact memory use `data/aion/` by default. Next.js-to-runtime memory rewrites work through mapped IPv4 loopback after the loopback predicate fix. |
| Owner controls | **Implemented, tested, live-verified** | HMAC owner sessions, cookie persistence, loopback/runtime bearer checks, CSRF header checks, approvals, and audit paths were exercised on the actual Next.js process at port 3001. |
| Voice | **Implemented, tested, unavailable on this host** | One-shot owner-gated capture, Whisper, Ollama, Piper, playback, cleanup, and bounded memory flow exist. `whisper-cli` is now present, but EMEET is disconnected and Piper is absent. No recording was attempted. |
| Vision | **Inventory only** | A built-in FaceTime camera is present as `/dev/video0` and `/dev/video1`; no visual-understanding provider or capture workflow is established. |
| Capabilities and MCP | **Implemented, tested** | Fixed capability registry, owner-authorized read-only MCP `runtime_status`, HTTP-only approvals, audit, and no arbitrary shell dispatch are covered by tests. Discovery is currently code/manifest based, not a general plugin marketplace. |
| Durable storage | **Implemented, tested** | SQLite is the local default; Postgres adapter, migration tooling, and a non-destructive tar.gz backup/verify/isolated-restore path now exist. Archives exclude secrets and media by default and are not encrypted. |
| Hardware | **Not implemented** | No Arduino/serial device is connected or documented in the repository. No motor or sensor activation was attempted. |
| Installation | **Partial** | Manual startup and reversible non-root systemd user-service artifacts are documented and tested. Update, rollback, and data-safe uninstall workflows remain incomplete. |

The private covenant path referenced by `AGENTS.md` (`/memories/repo/AION_PRIVATE_COVENANT.md`) was not present on this host. This roadmap therefore relies only on repository safety rules and verified code behavior; it does not recreate or infer private covenant content.

## Definition of AION

### AION today

AION is a local-first web application backed by a FastAPI runtime. It can provide local Ollama conversation, explicit durable memory, owner-authenticated Boardroom operations, fixed and audited runtime capabilities, controlled MCP request flows, Moltbook safety gates, and a designed-but-host-dependent one-shot voice path. Controlled autonomy is inactive by default.

### Intended end state

AION should become a dependable owner-operated Linux environment with:

1. A repeatable loopback installation and startup path.
2. Persistent owner session and clear authorization state.
3. Local conversation, bounded voice, durable memory, backup, and recovery.
4. A discoverable capability registry where every connector has explicit read/propose/approve/execute permissions and audit evidence.
5. Simulated hardware interfaces that can be tested without energizing actuators.
6. Separately verified vision and physical hardware adapters with emergency-stop and power boundaries.

This end state is still an application environment. A bootable AION OS image is a later product with separate hardware, installer, recovery, update, and security acceptance criteria.

## Dependency-ordered milestones

### M0 — Baseline and daily-use foundation

- **Outcome:** An operator can inspect readiness, start only owned loopback services, view health, and stop them safely.
- **Code:** `scripts/preflight_local.py`, `run.py`, `aion/config.py`, `aion/runtime_status.py`, `docs/LOCAL_DAILY_USE.md`.
- **Acceptance:** preflight reports missing/occupied dependencies without secrets; runtime binds loopback by default; health and status are truthful; unknown listeners are never stopped.
- **Tests:** `tests/test_preflight_local.py`, runtime status tests, focused live health check.
- **Remaining work:** add startup log rotation/diagnostics and validate the service templates on the target user manager.

### M1 — Boardroom owner access

- **Outcome:** Owner unlock persists for one bounded session and every protected operation rejects missing/invalid session or CSRF header.
- **Code:** `app/api/aion/owner-session/route.ts`, `lib/aion/owner-session.ts`, owner routes/components.
- **Acceptance:** login, cookie retention, status, logout, expiry, loopback HTTP behavior, and HTTPS behavior are tested on the actual Next.js process.
- **Tests:** add route-level/browser-independent cookie contract tests; live-check on an unused loopback port.
- **Blocker:** port 3000 is occupied by an unrelated service; do not stop it.

### M2 — Local conversation and memory

- **Outcome:** Browser conversation uses `aion:latest`, reports provider failure honestly, and preserves only the intended session/fact data.
- **Code:** `app/api/aion/chat/route.ts`, `lib/aion/local-reasoning.ts`, `aion/local_memory.py`, `app/api/internal/conversation`.
- **Acceptance:** local request/response round-trip, isolated session persistence, explicit remember/forget/replace, and no secret leakage.
- **Tests:** existing local intelligence/memory tests plus a live isolated-session check.

### M3 — Owner-initiated voice

- **Outcome:** One explicit UI action performs bounded capture, transcription, local reasoning, complete playback, cleanup, and truthful error reporting.
- **Code:** `aion/local_media.py`, `aion/local_voice.py`, `aion/local_voice_turn.py`, `aion/owner_voice.py`, `app/api/aion/voice/route.ts`.
- **Acceptance:** no background listening; capture requires local mode plus explicit gate and owner session; all media/transcript files are temporary; only loopback Ollama/Piper are used.
- **Tests:** existing voice tests with mocked media/processes; owner performs the first live capture only after EMEET and voice artifacts are intentionally installed.
- **Current status:** unavailable on this host; camera detection is not treated as voice readiness.

### M4 — Memory durability, backup, and recovery

- **Outcome:** Operator can back up isolated local data, verify the archive, restore to a separate path, and document rollback.
- **Code:** `aion/durable/`, `scripts/migrate_durable_storage.py`, `scripts/backup_local_data.py`.
- **Acceptance:** backup excludes secrets by default, preserves WAL-backed SQLite consistency, restore is non-destructive, and a recovery test runs against a disposable data directory. Archives are currently unencrypted.

### M5 — Capability, skills, plugins, and MCP registry

- **Outcome:** One inventory shows installed/reference-only capabilities, required credentials, network needs, permission level, owner approval requirement, and audit path.
- **Code:** `aion/capabilities.py`, `aion/mcp_server.py`, `aion-inventory.yaml`, `skills/`, `skills-lock.json`, contract generators.
- **Acceptance:** no connector is executable merely because it is installed or referenced; MCP exposes only read-only `runtime_status`; generated contracts remain in sync.
- **Current status:** fixed runtime registry and MCP gates are implemented; general plugin discovery is not.

### M6 — Maintainable Linux installation

- **Outcome:** A non-root install can create/update/remove the app, validate configuration, start services, rotate logs, and roll back a version.
- **Code:** new `scripts/install_local.sh` or package/service artifacts, `docs/LOCAL_DAILY_USE.md`, `docs/AION_OPERATOR_RUNBOOK.md`.
- **Acceptance:** install is idempotent, services bind loopback, secrets remain mode 600, uninstall does not delete data without explicit confirmation, and rollback is documented/tested.

### M7 — Vision and simulated hardware

- **Outcome:** Camera inventory and a simulated Arduino/HC-SR04/SG90 adapter can be exercised without opening a camera or moving a servo.
- **Code:** new typed adapter boundary under `aion/` plus simulator tests; do not add unrestricted serial or actuator commands.
- **Acceptance:** simulator covers sensor readings, servo limits, timeout, disconnect, emergency stop, and audit; physical adapter remains disabled until owner chooses hardware validation.

### M8 — Physical integration and future OS packaging

- **Outcome:** Only after M7 acceptance, document device permissions, power separation, emergency stop, safe boot state, and a supervised hardware test.
- **Acceptance:** no unattended actuator movement; recovery from power loss; explicit owner action for every physical test.
- **Not in current scope:** flashing disks, firmware changes, internet exposure, or claiming a bootable OS.

## Prioritized task list

### Blockers

1. Run the actual Next.js checkout on an unused loopback port and verify owner cookie login/logout and local chat round-trip.
2. Resolve or document the missing covenant dependency without copying private material into the repository.
3. Keep voice disabled until EMEET, Whisper, Piper, and their models are intentionally installed and verified.
4. Choose whether to use the verified smaller Ollama model for daily local conversation, or repair/profile `aion:latest`.

### Foundational

1. Validate the non-root user service lifecycle and add startup log rotation/diagnostics.
2. Generate a capability/integration inventory from one registry with explicit status and permissions.
3. Add a hardware simulator and safety contract before any serial adapter.
4. Schedule encrypted/off-host backups only after an owner-selected destination and key policy exist.

### Optional enhancements

1. Vision provider adapter after camera privacy and retention decisions.
2. Search/index improvements for memory after backup/recovery is stable.
3. Bootable-image research only after application installation and recovery are dependable.

## Decisions that remain owner choices

- Which host audio input and speaker should be used for the first live voice test; the current EMEET device is not connected.
- Whether local conversation transcripts should remain in SQLite, and the retention period for durable history.
- Whether to install AION as a user-level service now, or keep foreground startup until backup/recovery is accepted.
- Hardware power, emergency-stop, and physical placement requirements before any actuator integration.
