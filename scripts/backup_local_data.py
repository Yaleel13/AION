#!/usr/bin/env python3
"""Create, verify, or restore a non-destructive local AION data archive."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aion.durable.backup import BackupError, create_backup, restore_backup, verify_backup
from aion.durable.paths import resolve_durable_paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    backup = subparsers.add_parser("backup")
    backup.add_argument("--data-dir", default="")
    backup.add_argument("--output", required=True)
    backup.add_argument("--include-media", action="store_true")

    verify = subparsers.add_parser("verify")
    verify.add_argument("--archive", required=True)

    restore = subparsers.add_parser("restore")
    restore.add_argument("--archive", required=True)
    restore.add_argument("--target-dir", required=True)

    args = parser.parse_args()
    try:
        if args.command == "backup":
            data_dir = args.data_dir or str(resolve_durable_paths().root)
            result = create_backup(data_dir, args.output, include_media=args.include_media)
            payload = result.as_dict()
        elif args.command == "verify":
            payload = verify_backup(args.archive)
        else:
            payload = restore_backup(args.archive, args.target_dir)
    except BackupError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
