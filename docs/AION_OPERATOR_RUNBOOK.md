# AION Operator Runbook

## Safe local startup

1. From the repository root, run the passive check:

   ```bash
   .venv/bin/python scripts/preflight_local.py
   ```

2. If port 8000 is available and the report is ready, start FastAPI in one
   terminal:

   ```bash
   .venv/bin/python run.py
   ```

3. Start this checkout's frontend on an available port. Do not stop an
   unknown listener:

   ```bash
   npm run dev -- --port 3001
   ```

   The npm scripts bind Next.js to `127.0.0.1`; choose an unused port when
   port 3000 is occupied by another service.

4. Verify:

   ```bash
   curl http://127.0.0.1:8000/health
   curl http://127.0.0.1:8000/runtime/status
   ```

## Linux Mint application menu

Build with `npm run build` and install with `bash scripts/manage_user_services.sh install`. Open **AION OS** from the application menu. The launcher starts or reuses both user services and waits for FastAPI and the frontend before opening the conversation. The default addresses are `127.0.0.1:8000` and `127.0.0.1:3001`. To change them, set `APP_PORT` in `.env`, and set the matching `AION_RUNTIME_URL` and desired `AION_DESKTOP_PORT` in `.env.local`. Rebuild and restart the services after changing ports.

Open Boardroom from the top bar, ask AION to show projects or diagnostics, or visit `http://127.0.0.1:3001/owner`. The dedicated frontend trusts direct requests from this laptop's loopback interface. Local processes that can reach this listener are within that trust boundary. Keep the desktop listener private and use the standard authenticated configuration for hosted deployments. Boardroom actions require the matching browser origin and the existing request header. Consequential actions keep their explicit approvals.

## Verified daily-use model profile

The repository default remains `aion:latest` for compatibility and model
quality evaluation. For this 4-core host, the already installed
`llama3.2:1b-instruct-q4_K_M` profile is the verified daily-use option:

```dotenv
AION_RUNTIME_MODE=local
AION_LOCAL_MODEL=llama3.2:1b-instruct-q4_K_M
AION_LOCAL_CONTEXT=1024
AION_LOCAL_MAX_TOKENS=128
AION_OLLAMA_TIMEOUT_MS=120000
```

For systemd services, set these values in both private files: the runtime unit
loads `.env`, while Boardroom loads `.env` followed by `.env.local` (the latter
wins on duplicate keys). Do not commit either file. This profile completed
three consecutive full-route turns
in 23.7s cold, 5.1s warm, and 18.5s. It trades some context, answer length,
and the 3.2B model's answer quality for predictable CPU-only latency.
Selecting `AION_LOCAL_MODEL=aion:latest` remains supported and is preferred
when its substantially slower local generation is acceptable; set
`AION_LOCAL_MODEL=aion:latest`, `AION_LOCAL_CONTEXT=4096`, and
`AION_LOCAL_MAX_TOKENS=256` in both private files, then restart the services.

## Safe shutdown

Use `Ctrl-C` in the terminal that owns each foreground process. Do not use
name-based process killers and do not stop a process you did not start.

## Voice

Voice captures one bounded turn after you click the microphone. The desktop runtime enables capture by default and selects `aion:latest` for voice. Override these settings in `.env` using `AION_AUDIO_CAPTURE_ENABLED` and `AION_VOICE_MODEL`. Set `AION_WHISPER_BIN` or `AION_PIPER_BIN` when using custom executable paths.
The preflight must report EMEET, Whisper, Piper, models, Ollama, and playback
ready before recording. No automated test may open a microphone or move
hardware. Current host verification found no EMEET source and no Whisper/Piper
executables, so voice is unavailable.

## Data and recovery

Local durable data defaults to `data/aion/`, which is gitignored. Before
changing storage configuration, run the migration tool in dry-run mode:

```bash
.venv/bin/python scripts/migrate_durable_storage.py --dry-run
```

Create a consistent local archive outside the data directory. SQLite files are
snapshotted through SQLite's backup API, including WAL-mode databases:

```bash
.venv/bin/python scripts/backup_local_data.py backup \
  --output "$HOME/aion-backups/aion-$(date -u +%Y%m%dT%H%M%SZ).tgz"
.venv/bin/python scripts/backup_local_data.py verify \
  --archive "$HOME/aion-backups/<archive>.tgz"
```

The default archive includes SQLite databases plus activation/scheduler state,
but excludes `.env`, `.env.local`, `.env.save`, and `media/`. It records that
the archive is unencrypted. Use `--include-media` only when the owner
explicitly wants temporary voice artifacts included.

Restore only into a new or empty isolated directory:

```bash
.venv/bin/python scripts/backup_local_data.py restore \
  --archive "$HOME/aion-backups/<archive>.tgz" \
  --target-dir "$HOME/aion-recovery-test"
```

The restore command verifies checksums and SQLite integrity before copying.
Secrets require separate, owner-controlled recovery and must never be placed
in a shared archive. The current repository does not provide encryption or an
off-host backup destination.

## Optional non-root user services

This checkout includes reversible systemd user units for the FastAPI runtime
and production Boardroom. They bind to `127.0.0.1`, use `.env` and
`.env.local` as private `EnvironmentFile` inputs, and write logs to the
user's journal. Port 3000 remains untouched; Boardroom uses 3001 because that
port was selected during host verification.

The install command does **not** enable login startup and does not start
anything:

```bash
npm run build
.venv/bin/python scripts/preflight_local.py
bash scripts/manage_user_services.sh install
bash scripts/manage_user_services.sh status
```

Start and verify only the named AION units:

```bash
bash scripts/manage_user_services.sh start
bash scripts/manage_user_services.sh health
bash scripts/manage_user_services.sh status
journalctl --user -u aion-runtime.service -u aion-boardroom.service -n 100 --no-pager
```

Stop, restart, or completely remove the units:

```bash
bash scripts/manage_user_services.sh stop
bash scripts/manage_user_services.sh restart
bash scripts/manage_user_services.sh uninstall
```

The service installer refuses missing private environment files, the virtual
environment, or a production Next build. It does not resolve occupied ports
by stopping processes; choose another explicit service port in a reviewed
follow-up if 8000 or 3001 is occupied. `systemctl --user enable` is
intentionally not run. If the host's user manager is unavailable, continue
with the foreground commands above.

## Local desktop access boundary

The browser cannot report the Linux account that launched it to a loopback
HTTP application. A loopback address alone is therefore not treated as owner
authentication. `scripts/open_local_desktop.py` is the supported local path:
it runs as the logged-in account, reads the service credential only from
owner-readable configuration, and seeds a dedicated Firefox profile with the
same signed, expiring session format used by the Boardroom login route.

The session is still an ordinary owner session after launch. State-changing
routes retain CSRF and same-origin checks, private data and hardware remain
owner-gated, and fixed local Terminal capabilities remain the only execution
surface. The dedicated profile is intentionally separate from personal
browser profiles; clearing its cookies or running the launcher again is the
recovery path. This does not protect against a malicious process already
running as the same OS user.

## Local intelligence evidence

The repository default remains `aion:latest`. On the current host, Ollama
listed that model but a bounded 35-second generation did not return. The
installed `llama3.2:1b-instruct-q4_K_M` model returned HTTP 200 in
approximately 4.9 seconds during a minimal direct bounded probe, but the full
Next.js conversation route returned three isolated turns in 23.7s cold, 5.1s
warm, and 18.5s with 1024 context and 128 output tokens. The full route sent
only 3,734-3,747 bytes to Ollama; prompt size was not the limiting factor.
`aion:latest` still did not return within 120 seconds, including a minimal
direct probe, while its runner used about 2.6 GB RSS and 100% CPU. Local
replies use `AION_LOCAL_MAX_TOKENS` (default 256), and timeout failures are
reported separately from provider-unavailable failures. Do not change
`AION_LOCAL_MODEL` until the owner chooses whether latency or the AION model
profile is the priority.
