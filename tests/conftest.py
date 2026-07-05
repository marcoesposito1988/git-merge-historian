"""Shared pytest fixtures: build throwaway git repos with real conflicts."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

# Make the src/ package importable without an install step.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=check
    )


def _init(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "commit.gpgsign", "false")


def _write(repo: Path, rel: str, content: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def _commit(repo: Path, msg: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


@pytest.fixture()
def merge_conflict_repo(tmp_path: Path) -> Path:
    """A repo mid-merge with one conflicted file plus co-changed siblings."""
    repo = tmp_path / "merge"
    _init(repo)

    # Base commit: a calculator module and a helper it uses.
    _write(repo, "calc.py",
           "def add(a, b):\n    return a + b\n\n"
           "def total(items):\n    return sum(items)\n")
    _write(repo, "helpers.py", "def clamp(x):\n    return x\n")
    _commit(repo, "base: calc + helpers")

    # feature branch: rename total -> summate, and touch helpers in same commit.
    git(repo, "checkout", "-q", "-b", "feature")
    _write(repo, "calc.py",
           "def add(a, b):\n    return a + b\n\n"
           "def summate(items):\n    return sum(items)\n")
    _write(repo, "helpers.py", "def clamp(x):\n    return max(0, x)\n")
    _commit(repo, "feature: rename total->summate; clamp floors at 0")

    # main branch: change total's implementation for a different reason.
    git(repo, "checkout", "-q", "main")
    _write(repo, "calc.py",
           "def add(a, b):\n    return a + b\n\n"
           "def total(items):\n    return sum(i for i in items if i is not None)\n")
    _commit(repo, "main: total() skips None values")

    # Merge feature into main -> conflict in calc.py.
    git(repo, "merge", "feature", "-m", "merge feature", check=False)
    return repo


@pytest.fixture()
def rebase_conflict_repo(tmp_path: Path) -> Path:
    """A repo stopped mid-rebase with a conflict (sides swapped)."""
    repo = tmp_path / "rebase"
    _init(repo)
    _write(repo, "app.py", "VERSION = 1\n")
    _commit(repo, "base")

    git(repo, "checkout", "-q", "-b", "topic")
    _write(repo, "app.py", "VERSION = 2  # topic\n")
    _commit(repo, "topic: bump to 2")

    git(repo, "checkout", "-q", "main")
    _write(repo, "app.py", "VERSION = 99  # main\n")
    _commit(repo, "main: bump to 99")

    git(repo, "checkout", "-q", "topic")
    git(repo, "rebase", "main", check=False)  # conflict on app.py
    return repo
