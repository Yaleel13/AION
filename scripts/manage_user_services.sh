#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
RUNTIME_UNIT="aion-runtime.service"
BOARDROOM_UNIT="aion-boardroom.service"

usage() {
  printf 'Usage: %s {install|uninstall|start|stop|restart|status|health}\n' "$0"
}

require_systemd_user() {
  command -v systemctl >/dev/null 2>&1 || {
    printf 'systemctl is required for user services.\n' >&2
    exit 1
  }
  systemctl --user show-environment >/dev/null 2>&1 || {
    printf 'The systemd user manager is unavailable for this account.\n' >&2
    exit 1
  }
}

render_units() {
  local node_bin="$1"
  for unit in "$UNIT_DIR/$RUNTIME_UNIT" "$UNIT_DIR/$BOARDROOM_UNIT"; do
    if [[ -e "$unit" ]] && ! grep -Fq '# Managed by AION scripts/manage_user_services.sh' "$unit"; then
      printf 'Refusing to overwrite existing unrelated unit: %s\n' "$unit" >&2
      exit 1
    fi
  done
  mkdir -p "$UNIT_DIR"
  sed "s#@NODE_BIN@#${node_bin}#g" \
    "$ROOT/deploy/systemd/aion-runtime.service.in" >"$UNIT_DIR/$RUNTIME_UNIT"
  sed "s#@NODE_BIN@#${node_bin}#g" \
    "$ROOT/deploy/systemd/aion-boardroom.service.in" >"$UNIT_DIR/$BOARDROOM_UNIT"
  chmod 0644 "$UNIT_DIR/$RUNTIME_UNIT" "$UNIT_DIR/$BOARDROOM_UNIT"
}

install_units() {
  require_systemd_user
  [[ -x "$ROOT/.venv/bin/python" ]] || {
    printf 'Missing executable %s/.venv/bin/python.\n' "$ROOT" >&2
    exit 1
  }
  [[ -f "$ROOT/.env" && -f "$ROOT/.env.local" ]] || {
    printf 'Both .env and .env.local are required; create them privately first.\n' >&2
    exit 1
  }
  [[ -x "$ROOT/node_modules/next/dist/bin/next" ]] || {
    printf 'Missing production Next.js build or dependencies. Run npm ci and npm run build first.\n' >&2
    exit 1
  }
  local node_bin
  node_bin="$(command -v node || true)"
  [[ -x "$node_bin" ]] || {
    printf 'Node.js is not available on the current PATH.\n' >&2
    exit 1
  }
  [[ -f "$ROOT/.next/BUILD_ID" ]] || {
    printf 'Missing production Next.js build. Run npm run build first.\n' >&2
    exit 1
  }
  render_units "$(readlink -f "$node_bin")"
  mkdir -p "$DESKTOP_DIR"
  sed "s#@ROOT@#${ROOT}#g" "$ROOT/deploy/systemd/aion.desktop.in" >"$DESKTOP_DIR/aion.desktop"
  chmod 0644 "$DESKTOP_DIR/aion.desktop"
  systemctl --user daemon-reload
  printf 'Installed user units without enabling login startup:\n  %s\n  %s\n' \
    "$UNIT_DIR/$RUNTIME_UNIT" "$UNIT_DIR/$BOARDROOM_UNIT"
}

uninstall_units() {
  require_systemd_user
  systemctl --user disable --now "$BOARDROOM_UNIT" "$RUNTIME_UNIT" >/dev/null 2>&1 || true
  rm -f "$UNIT_DIR/$BOARDROOM_UNIT" "$UNIT_DIR/$RUNTIME_UNIT"
  rm -f "$DESKTOP_DIR/aion.desktop"
  systemctl --user daemon-reload
  printf 'Removed AION user units. No repository or environment files were changed.\n'
}

case "${1:-}" in
  install)
    install_units
    ;;
  uninstall)
    uninstall_units
    ;;
  start|stop|restart|status)
    require_systemd_user
    case "$1" in
      start) systemctl --user start "$RUNTIME_UNIT" "$BOARDROOM_UNIT" ;;
      stop) systemctl --user stop "$BOARDROOM_UNIT" "$RUNTIME_UNIT" ;;
      restart) systemctl --user restart "$RUNTIME_UNIT" "$BOARDROOM_UNIT" ;;
      status) systemctl --user --no-pager --full status "$RUNTIME_UNIT" "$BOARDROOM_UNIT" ;;
    esac
    ;;
  health)
    curl --fail --silent --show-error --max-time 5 http://127.0.0.1:8000/health
    printf '\n'
    curl --fail --silent --show-error --max-time 10 http://127.0.0.1:3001/api/aion/owner-session
    printf '\n'
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
