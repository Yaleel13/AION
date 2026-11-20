from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from aion.durable.backup import BackupError, create_backup, restore_backup, verify_backup


def _seed_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript(
        """
        CREATE TABLE memory_facts (id INTEGER PRIMARY KEY, content TEXT NOT NULL);
        CREATE TABLE audit_events (id INTEGER PRIMARY KEY, action TEXT NOT NULL);
        CREATE TABLE approvals (id INTEGER PRIMARY KEY, decision TEXT NOT NULL);
        INSERT INTO memory_facts VALUES (1, 'local recovery test');
        INSERT INTO audit_events VALUES (1, 'backup-test');
        INSERT INTO approvals VALUES (1, 'approved');
        """
    )
    connection.commit()
    connection.close()


def test_backup_snapshots_wal_database_and_excludes_secrets_and_media(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    _seed_database(data_dir / "phase2.db")
    (data_dir / ".env").write_text("PRIVATE=do-not-archive", encoding="utf-8")
    (data_dir / "media").mkdir()
    (data_dir / "media" / "voice.wav").write_bytes(b"temporary")

    archive = tmp_path / "backups" / "aion.tgz"
    result = create_backup(data_dir, archive)
    report = verify_backup(archive)

    assert result.databases == ("phase2.db",)
    assert report["ok"] is True
    assert report["media_included"] is False
    assert report["secrets_included"] is False
    assert "phase2.db" in report["databases"]

    restored = tmp_path / "restored"
    restore_backup(archive, restored)
    with sqlite3.connect(restored / "phase2.db") as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT content FROM memory_facts").fetchone()[0] == "local recovery test"
        assert connection.execute("SELECT action FROM audit_events").fetchone()[0] == "backup-test"
        assert connection.execute("SELECT decision FROM approvals").fetchone()[0] == "approved"
    assert not (restored / ".env").exists()
    assert not (restored / "media").exists()


def test_backup_can_explicitly_include_media(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    _seed_database(data_dir / "sessions.db")
    (data_dir / "media").mkdir()
    (data_dir / "media" / "voice.wav").write_bytes(b"temporary")

    archive = tmp_path / "aion-with-media.tgz"
    create_backup(data_dir, archive, include_media=True)
    report = verify_backup(archive)
    assert report["media_included"] is True

    restored = tmp_path / "restored"
    restore_backup(archive, restored)
    assert (restored / "media" / "voice.wav").read_bytes() == b"temporary"


def test_backup_rejects_live_root_output_and_nonempty_restore_target(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    _seed_database(data_dir / "phase2.db")
    with pytest.raises(BackupError, match="outside"):
        create_backup(data_dir, data_dir / "backup.tgz")

    archive = tmp_path / "backup.tgz"
    create_backup(data_dir, archive)
    with pytest.raises(BackupError, match="already exists"):
        create_backup(data_dir, archive)

    target = tmp_path / "target"
    target.mkdir()
    (target / "existing").write_text("do not overwrite", encoding="utf-8")
    with pytest.raises(BackupError, match="new or empty"):
        restore_backup(archive, target)


def test_verify_rejects_tampered_archive(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    _seed_database(data_dir / "phase2.db")
    archive = tmp_path / "backup.tgz"
    create_backup(data_dir, archive)
    tampered = tmp_path / "tampered.tgz"
    tampered.write_bytes(archive.read_bytes()[:-16])
    with pytest.raises(BackupError):
        verify_backup(tampered)
