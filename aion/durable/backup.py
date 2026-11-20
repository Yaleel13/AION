"""Consistent, non-destructive backups for local AION SQLite state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tarfile
import tempfile
from typing import Any


BACKUP_ROOT = "aion-backup"
BACKUP_VERSION = 1
DATABASE_GLOB = "*.db"
OPTIONAL_DIRECTORIES = ("activation", "scheduler")


class BackupError(RuntimeError):
    """A backup archive or restore target is invalid."""


@dataclass(frozen=True)
class BackupResult:
    archive: str
    files: tuple[str, ...]
    databases: tuple[str, ...]
    media_included: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "archive": self.archive,
            "files": list(self.files),
            "databases": list(self.databases),
            "media_included": self.media_included,
        }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative(path: Path, root: Path) -> str:
    try:
        relative = path.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise BackupError(f"Path is outside the backup root: {path}") from exc
    return relative.as_posix()


def _integrity_check(path: Path) -> str:
    try:
        with sqlite3.connect(str(path)) as connection:
            result = connection.execute("PRAGMA integrity_check").fetchone()
    except sqlite3.Error as exc:
        raise BackupError(f"SQLite integrity check failed for {path.name}") from exc
    value = result[0] if result else None
    if value != "ok":
        raise BackupError(f"SQLite integrity check failed for {path.name}: {value}")
    return "ok"


def _snapshot_database(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with sqlite3.connect(str(source)) as source_connection:
            with sqlite3.connect(str(destination)) as destination_connection:
                source_connection.backup(destination_connection)
    except sqlite3.Error as exc:
        raise BackupError(f"Could not snapshot SQLite database {source.name}") from exc
    _integrity_check(destination)


def _copy_regular_file(source: Path, destination: Path) -> None:
    if not source.is_file():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def _archive_members(archive: Path) -> list[tarfile.TarInfo]:
    try:
        with tarfile.open(archive, "r:gz") as stream:
            members = stream.getmembers()
    except (EOFError, OSError, tarfile.TarError) as exc:
        raise BackupError("Backup archive cannot be opened") from exc
    for member in members:
        target = Path(member.name)
        if target.is_absolute() or ".." in target.parts:
            raise BackupError("Backup archive contains an unsafe path")
    return members


def _read_verified_archive(archive: Path, temporary: Path) -> tuple[dict[str, Any], Path]:
    members = _archive_members(archive)
    try:
        with tarfile.open(archive, "r:gz") as stream:
            stream.extractall(temporary, filter="data")
    except (EOFError, OSError, tarfile.TarError) as exc:
        raise BackupError("Backup archive could not be extracted") from exc

    root = temporary / BACKUP_ROOT
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise BackupError("Backup manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BackupError("Backup manifest is invalid") from exc
    if manifest.get("version") != BACKUP_VERSION or not isinstance(manifest.get("files"), list):
        raise BackupError("Unsupported backup manifest")

    names = {member.name for member in members}
    for entry in manifest["files"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise BackupError("Backup manifest contains an invalid file entry")
        relative = entry["path"]
        archive_name = f"{BACKUP_ROOT}/files/{relative}"
        if archive_name not in names:
            raise BackupError(f"Backup file is missing: {relative}")
        file_path = root / "files" / relative
        if not file_path.is_file() or _sha256(file_path) != entry.get("sha256"):
            raise BackupError(f"Backup file checksum failed: {relative}")
        if file_path.name.endswith(".db"):
            _integrity_check(file_path)
    return manifest, root / "files"


def create_backup(
    data_dir: str | Path,
    archive: str | Path,
    *,
    include_media: bool = False,
) -> BackupResult:
    """Create a consistent archive without modifying the source data."""
    root = Path(data_dir).expanduser().resolve()
    output = Path(archive).expanduser().resolve()
    if not root.is_dir():
        raise BackupError(f"Data directory does not exist: {root}")
    try:
        output.relative_to(root)
    except ValueError:
        pass
    else:
        raise BackupError("Backup archive must be outside the data directory")
    if output.exists():
        raise BackupError(f"Backup archive already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    databases = sorted(path for path in root.glob(DATABASE_GLOB) if path.is_file())
    if not databases:
        raise BackupError("No SQLite databases found in the data directory")

    with tempfile.TemporaryDirectory(prefix=".aion-backup-", dir=output.parent) as directory:
        staging = Path(directory) / BACKUP_ROOT / "files"
        entries: list[dict[str, Any]] = []
        for source in databases:
            relative = _relative(source, root)
            destination = staging / relative
            _snapshot_database(source, destination)
            entries.append({
                "path": relative,
                "size": destination.stat().st_size,
                "sha256": _sha256(destination),
                "sqlite_integrity": "ok",
            })

        for directory_name in OPTIONAL_DIRECTORIES:
            source_directory = root / directory_name
            if source_directory.is_dir():
                for source in sorted(path for path in source_directory.rglob("*") if path.is_file()):
                    relative = _relative(source, root)
                    destination = staging / relative
                    _copy_regular_file(source, destination)
                    entries.append({
                        "path": relative,
                        "size": destination.stat().st_size,
                        "sha256": _sha256(destination),
                    })

        if include_media:
            media_directory = root / "media"
            if media_directory.is_dir():
                for source in sorted(path for path in media_directory.rglob("*") if path.is_file()):
                    relative = _relative(source, root)
                    destination = staging / relative
                    _copy_regular_file(source, destination)
                    entries.append({
                        "path": relative,
                        "size": destination.stat().st_size,
                        "sha256": _sha256(destination),
                    })

        manifest = {
            "version": BACKUP_VERSION,
            "created_at": _utc_now(),
            "source": "aion-local-sqlite",
            "media_included": include_media,
            "secrets_included": False,
            "encryption": "none",
            "files": entries,
            "excluded_by_default": [".env", ".env.local", ".env.save", "media/"],
        }
        manifest_path = staging.parent / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        with tarfile.open(output, "w:gz") as stream:
            stream.add(staging.parent, arcname=BACKUP_ROOT)
    output.chmod(0o600)
    files = tuple(entry["path"] for entry in entries)
    return BackupResult(
        archive=str(output),
        files=files,
        databases=tuple(entry["path"] for entry in entries if entry["path"].endswith(".db")),
        media_included=include_media,
    )


def verify_backup(archive: str | Path) -> dict[str, Any]:
    """Verify archive safety, checksums, and SQLite integrity in isolation."""
    path = Path(archive).expanduser().resolve()
    if not path.is_file():
        raise BackupError(f"Backup archive does not exist: {path}")
    with tempfile.TemporaryDirectory(prefix=".aion-backup-verify-") as directory:
        manifest, files_root = _read_verified_archive(path, Path(directory))
        databases = [
            entry["path"] for entry in manifest["files"]
            if isinstance(entry, dict) and str(entry.get("path", "")).endswith(".db")
        ]
        return {
            "ok": True,
            "archive": str(path),
            "files": len(manifest["files"]),
            "databases": databases,
            "media_included": bool(manifest.get("media_included")),
            "secrets_included": bool(manifest.get("secrets_included")),
            "encryption": manifest.get("encryption"),
            "size": sum((files_root / entry["path"]).stat().st_size for entry in manifest["files"]),
        }


def restore_backup(archive: str | Path, target_dir: str | Path) -> dict[str, Any]:
    """Restore a verified archive into a new or empty directory only."""
    target = Path(target_dir).expanduser().resolve()
    if target.exists() and any(target.iterdir()):
        raise BackupError("Restore target must be new or empty")
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".aion-backup-restore-") as directory:
        manifest, files_root = _read_verified_archive(Path(archive).expanduser().resolve(), Path(directory))
        for entry in manifest["files"]:
            relative = Path(entry["path"])
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(files_root / relative, destination)
    return {
        "ok": True,
        "target": str(target),
        "files": [entry["path"] for entry in manifest["files"]],
        "media_included": bool(manifest.get("media_included")),
    }
