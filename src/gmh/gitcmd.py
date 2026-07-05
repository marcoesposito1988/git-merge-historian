"""Thin, dependency-free wrapper around the ``git`` executable."""

from __future__ import annotations

import subprocess
from typing import List, Optional, Sequence


class GitError(RuntimeError):
    """A git invocation exited non-zero."""

    def __init__(self, args: Sequence[str], returncode: int, stderr: str):
        self.args = list(args)
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(
            "git {cmd} failed ({code}): {err}".format(
                cmd=" ".join(args), code=returncode, err=stderr.strip()
            )
        )


def _run(args: Sequence[str], cwd: Optional[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def git_text(
    args: Sequence[str],
    cwd: Optional[str] = None,
    check: bool = True,
) -> str:
    """Run git and return stdout decoded as UTF-8 (invalid bytes replaced)."""
    proc = _run(args, cwd)
    err = proc.stderr.decode("utf-8", "replace")
    if check and proc.returncode != 0:
        raise GitError(args, proc.returncode, err)
    return proc.stdout.decode("utf-8", "replace")


def git_bytes(
    args: Sequence[str],
    cwd: Optional[str] = None,
    check: bool = True,
) -> bytes:
    """Run git and return raw stdout bytes (for blob content)."""
    proc = _run(args, cwd)
    if check and proc.returncode != 0:
        raise GitError(args, proc.returncode, proc.stderr.decode("utf-8", "replace"))
    return proc.stdout


def git_ok(args: Sequence[str], cwd: Optional[str] = None) -> bool:
    """Return True if git exits zero, else False (never raises on exit code)."""
    return _run(args, cwd).returncode == 0


def git_lines(args: Sequence[str], cwd: Optional[str] = None) -> List[str]:
    """Run git and return stdout split into lines, trailing blank dropped."""
    out = git_text(args, cwd)
    if out.endswith("\n"):
        out = out[:-1]
    return out.split("\n") if out else []
