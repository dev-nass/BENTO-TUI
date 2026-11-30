"""Git repository change detection and push helpers for syncing the SQLite heatmap."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True, slots=True)
class GitSyncStatus:
    """Git repository sync state for a SQLite database file."""

    in_repo: bool
    repo_root: Path | None = None
    db_rel_path: str = ""
    branch: str = ""
    remote_label: str = ""
    has_uncommitted_changes: bool = False
    unpushed_commits: int = 0

    @property
    def needs_sync(self) -> bool:
        """Return True when the database has uncommitted or unpushed changes."""
        return self.in_repo and (self.has_uncommitted_changes or self.unpushed_commits > 0)


@dataclass(frozen=True, slots=True)
class GitSyncResult:
    """Outcome of committing and pushing database changes."""

    ok: bool
    message: str


def _run_git(
    cwd: Path,
    *args: str,
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[str] | None:
    """Run a non-interactive git command inside *cwd*, returning None if unavailable."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=env,
            timeout=timeout,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def _git_error(res: subprocess.CompletedProcess[str] | None, fallback: str) -> str:
    """Extract a concise error message from a failed git subprocess result."""
    if res is None:
        return f"{fallback}: git command timed out or is not installed."
    detail = (res.stderr or res.stdout or "").strip()
    if not detail:
        return fallback
    first_line = detail.splitlines()[0].strip()
    return f"{fallback}: {first_line}"


def _resolve_branch(repo_root: Path) -> str:
    """Return the active branch name, supporting unborn branches as well as detached HEAD."""
    sym_res = _run_git(repo_root, "symbolic-ref", "--short", "HEAD")
    if sym_res is not None and sym_res.returncode == 0 and sym_res.stdout.strip():
        return sym_res.stdout.strip()
    head_res = _run_git(repo_root, "rev-parse", "--abbrev-ref", "HEAD")
    return head_res.stdout.strip() if head_res is not None and head_res.returncode == 0 else ""


def _resolve_tracking_ref(repo_root: Path, branch: str) -> tuple[str, str]:
    """Return (comparison_ref, display_label) for the active branch's remote target."""
    up_res = _run_git(repo_root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if up_res is not None and up_res.returncode == 0:
        upstream = up_res.stdout.strip()
        if upstream:
            return upstream, upstream

    if branch and branch != "HEAD":
        origin_res = _run_git(repo_root, "remote", "get-url", "origin")
        if origin_res is not None and origin_res.returncode == 0:
            candidate = f"origin/{branch}"
            verify = _run_git(repo_root, "rev-parse", "--verify", "--quiet", candidate)
            if verify is not None and verify.returncode == 0:
                return candidate, candidate
            return "", candidate

    return "", ""


def inspect_db_sync_status(db_path: Path | str) -> GitSyncStatus:
    """Inspect whether *db_path* resides in a Git repo and has unsynced changes."""
    if str(db_path) == ":memory:":
        return GitSyncStatus(in_repo=False)

    resolved_db = Path(db_path).resolve()
    if not resolved_db.parent.exists():
        return GitSyncStatus(in_repo=False)

    top_res = _run_git(resolved_db.parent, "rev-parse", "--show-toplevel")
    if top_res is None or top_res.returncode != 0:
        return GitSyncStatus(in_repo=False)

    repo_root = Path(top_res.stdout.strip()).resolve()
    try:
        rel_path = resolved_db.relative_to(repo_root).as_posix()
    except ValueError:
        return GitSyncStatus(in_repo=False)

    status_res = _run_git(repo_root, "status", "--porcelain", "--", rel_path)
    has_uncommitted = bool(
        status_res is not None and status_res.returncode == 0 and status_res.stdout.strip()
    )

    branch = _resolve_branch(repo_root)

    compare_ref, remote_label = _resolve_tracking_ref(repo_root, branch)
    unpushed = 0
    if compare_ref:
        cnt_res = _run_git(repo_root, "rev-list", "--count", f"{compare_ref}..HEAD", "--", rel_path)
        if cnt_res is not None and cnt_res.returncode == 0:
            raw_cnt = cnt_res.stdout.strip()
            if raw_cnt.isdigit():
                unpushed = int(raw_cnt)

    return GitSyncStatus(
        in_repo=True,
        repo_root=repo_root,
        db_rel_path=rel_path,
        branch=branch,
        remote_label=remote_label,
        has_uncommitted_changes=has_uncommitted,
        unpushed_commits=unpushed,
    )


def sync_db_to_remote(db_path: Path | str, *, commit_message: str | None = None) -> GitSyncResult:
    """Stage, commit (if modified), and push *db_path* to the repository remote."""
    status = inspect_db_sync_status(db_path)
    if not status.in_repo or status.repo_root is None:
        return GitSyncResult(ok=False, message="Database is not inside a Git repository.")
    if not status.needs_sync:
        return GitSyncResult(ok=True, message="Heatmap database is already up to date.")

    repo_root = status.repo_root
    rel_path = status.db_rel_path

    if status.has_uncommitted_changes:
        add_res = _run_git(repo_root, "add", "--", rel_path)
        if add_res is None or add_res.returncode != 0:
            return GitSyncResult(ok=False, message=_git_error(add_res, "Failed to stage SQLite database"))

        msg = commit_message or f"Sync heatmap data ({datetime.now().strftime('%Y-%m-%d %H:%M')})"
        commit_res = _run_git(repo_root, "commit", "-m", msg, "--", rel_path)
        if commit_res is None or commit_res.returncode != 0:
            reset_res = _run_git(repo_root, "reset", "-q", "HEAD", "--", rel_path)
            if reset_res is None or reset_res.returncode != 0:
                _run_git(repo_root, "rm", "--cached", "-q", "--", rel_path)
            return GitSyncResult(ok=False, message=_git_error(commit_res, "Failed to commit SQLite database"))

    up_res = _run_git(repo_root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    has_upstream = up_res is not None and up_res.returncode == 0 and bool(up_res.stdout.strip())

    if has_upstream:
        push_res = _run_git(repo_root, "push", timeout=60.0)
    elif status.branch and status.branch != "HEAD":
        origin_res = _run_git(repo_root, "remote", "get-url", "origin")
        if origin_res is None or origin_res.returncode != 0:
            return GitSyncResult(
                ok=False,
                message="Committed locally, but no 'origin' Git remote is configured to push to.",
            )
        push_res = _run_git(repo_root, "push", "-u", "origin", status.branch, timeout=60.0)
    else:
        return GitSyncResult(
            ok=False,
            message="Committed locally, but detached HEAD has no target branch to push.",
        )

    if push_res is None or push_res.returncode != 0:
        return GitSyncResult(ok=False, message=_git_error(push_res, "Failed to push to GitHub"))

    target = status.remote_label or "remote"
    return GitSyncResult(ok=True, message=f"Synced and pushed {rel_path} to {target}.")
