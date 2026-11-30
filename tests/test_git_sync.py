"""Tests for Git change detection and repository sync of the SQLite database."""

from __future__ import annotations

import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from bentotui.git_sync import inspect_db_sync_status, sync_db_to_remote
from bentotui.storage import SQLiteStore


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def _init_clone_with_bare_remote(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create a bare remote + cloned repo containing a tracked data/bentotui.db."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)

    work = tmp_path / "repo"
    subprocess.run(["git", "clone", str(remote), str(work)], check=True, capture_output=True)
    _git(work, "config", "user.name", "Test User")
    _git(work, "config", "user.email", "test@example.com")
    _git(work, "checkout", "-b", "main")

    db_path = work / "data" / "bentotui.db"
    store = SQLiteStore(db_path)
    store.close()

    (work / "README.md").write_text("# Test\n", encoding="utf-8")
    _git(work, "add", "README.md", "data/bentotui.db")
    _git(work, "commit", "-m", "Initial commit")
    _git(work, "push", "-u", "origin", "main")
    return remote, work, db_path


def test_non_repo_and_memory_paths_skip_sync(tmp_path: Path):
    assert not inspect_db_sync_status(":memory:").in_repo
    assert not inspect_db_sync_status(":memory:").needs_sync

    plain_db = tmp_path / "plain" / "bentotui.db"
    store = SQLiteStore(plain_db)
    store.close()
    status = inspect_db_sync_status(plain_db)
    assert not status.in_repo
    assert not status.needs_sync


def test_detects_sqlite_changes_and_pushes_only_db(tmp_path: Path):
    remote, work, db_path = _init_clone_with_bare_remote(tmp_path)

    # Reopening without writing keeps the file byte-identical and clean
    store = SQLiteStore(db_path)
    store.close()
    clean = inspect_db_sync_status(db_path)
    assert clean.in_repo
    assert not clean.needs_sync

    # Modify the DB and also leave an unrelated file modified in the repo
    (work / "README.md").write_text("# Uncommitted code edit\n", encoding="utf-8")
    store = SQLiteStore(db_path)
    now = datetime(2026, 11, 30, 10, 0)
    store.record_session(
        started_at=now,
        ended_at=now + timedelta(minutes=30),
        duration_minutes=30,
    )
    store.close()

    dirty = inspect_db_sync_status(db_path)
    assert dirty.has_uncommitted_changes
    assert dirty.needs_sync
    assert dirty.db_rel_path == "data/bentotui.db"

    result = sync_db_to_remote(db_path, commit_message="Sync test session")
    assert result.ok
    assert not inspect_db_sync_status(db_path).needs_sync

    # Unrelated file must remain dirty (not swept into the DB sync commit)
    porcelain = _git(work, "status", "--porcelain")
    assert "README.md" in porcelain
    assert "data/bentotui.db" not in porcelain

    # Remote bare repo received the commit
    remote_log = _git(remote, "log", "-n", "1", "--pretty=%s", "main")
    assert remote_log == "Sync test session"


def test_detects_unpushed_db_commits_and_handles_push_failure(tmp_path: Path):
    remote, work, db_path = _init_clone_with_bare_remote(tmp_path)

    store = SQLiteStore(db_path)
    now = datetime(2026, 11, 30, 11, 0)
    store.record_session(
        started_at=now,
        ended_at=now + timedelta(minutes=25),
        duration_minutes=25,
    )
    store.close()

    _git(work, "add", "data/bentotui.db")
    _git(work, "commit", "-m", "Local commit before push")

    unpushed = inspect_db_sync_status(db_path)
    assert not unpushed.has_uncommitted_changes
    assert unpushed.unpushed_commits == 1
    assert unpushed.needs_sync

    # Point origin to a nonexistent path to verify failure is surfaced cleanly
    _git(work, "remote", "set-url", "origin", str(tmp_path / "missing-remote.git"))
    failed = sync_db_to_remote(db_path)
    assert not failed.ok
    assert "Failed to push" in failed.message

    # Restore valid remote and verify sync finishes cleanly
    _git(work, "remote", "set-url", "origin", str(remote))
    ok = sync_db_to_remote(db_path)
    assert ok.ok
    assert not inspect_db_sync_status(db_path).needs_sync
