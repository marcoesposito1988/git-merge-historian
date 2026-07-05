"""Locate conflicted files, read their three index stages, and parse hunks."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional

from .gitcmd import GitError, git_text


# Index stage numbers used by git during a conflicted merge.
STAGE_BASE = 1   # common ancestor
STAGE_OURS = 2   # current branch (HEAD)
STAGE_THEIRS = 3  # incoming commit


@dataclass
class Hunk:
    """One ``<<<<<<< ... >>>>>>>`` region in the working-tree file."""

    index: int
    start_line: int          # 1-based line of the '<<<<<<<' marker
    end_line: int            # 1-based line of the '>>>>>>>' marker
    ours: List[str] = field(default_factory=list)     # lines (no newline)
    base: Optional[List[str]] = None                   # only present with diff3
    theirs: List[str] = field(default_factory=list)

    def ours_text(self) -> str:
        return "\n".join(self.ours)

    def theirs_text(self) -> str:
        return "\n".join(self.theirs)

    def base_text(self) -> Optional[str]:
        return None if self.base is None else "\n".join(self.base)


@dataclass
class ConflictedFile:
    path: str                          # repo-relative
    hunks: List[Hunk]
    base_blob: Optional[str]           # full stage-1 content (may be None)
    ours_blob: Optional[str]           # full stage-2 content (may be None)
    theirs_blob: Optional[str]         # full stage-3 content (may be None)
    working_text: Optional[str]        # current on-disk content
    note: str = ""                     # e.g. delete/modify, add/add, binary

    @property
    def has_markers(self) -> bool:
        return bool(self.hunks)


def unmerged_paths(root: str) -> List[str]:
    """Return repo-relative paths of all unmerged (conflicted) files."""
    # ls-files -u lists one line per stage; collapse to unique paths, ordered.
    # NUL-delimited so paths with spaces/newlines are handled correctly.
    seen: List[str] = []
    raw = git_text(["ls-files", "-u", "-z"], cwd=root)
    for entry in raw.split("\0"):
        if not entry:
            continue
        # format: "<mode> <sha> <stage>\t<path>"
        tab = entry.find("\t")
        if tab == -1:
            continue
        path = entry[tab + 1 :]
        if path not in seen:
            seen.append(path)
    return seen


def _stage_blob(root: str, stage: int, path: str) -> Optional[str]:
    try:
        return git_text(["show", f":{stage}:{path}"], cwd=root, check=True)
    except GitError:
        return None  # stage absent (e.g. add/add has no base; delete has no side)


def _read_working(root: str, path: str) -> Optional[str]:
    full = os.path.join(root, path)
    if not os.path.isfile(full):
        return None
    try:
        with open(full, "r", encoding="utf-8", errors="strict") as fh:
            return fh.read()
    except (UnicodeDecodeError, OSError):
        return None  # binary or unreadable


def parse_hunks(working_text: str) -> List[Hunk]:
    """Parse conflict markers, supporting both merge and diff3 styles."""
    hunks: List[Hunk] = []
    lines = working_text.split("\n")
    section = None   # "ours" | "base" | "theirs" | None
    cur: Optional[Hunk] = None

    for i, line in enumerate(lines):
        if line.startswith("<<<<<<<"):
            cur = Hunk(index=len(hunks) + 1, start_line=i + 1, end_line=i + 1)
            section = "ours"
        elif cur is not None and line.startswith("|||||||"):
            cur.base = []
            section = "base"
        elif cur is not None and (line == "=======" or line.startswith("=======")):
            section = "theirs"
        elif cur is not None and line.startswith(">>>>>>>"):
            cur.end_line = i + 1
            hunks.append(cur)
            cur, section = None, None
        elif cur is not None:
            if section == "ours":
                cur.ours.append(line)
            elif section == "base" and cur.base is not None:
                cur.base.append(line)
            elif section == "theirs":
                cur.theirs.append(line)
    return hunks


def load_conflicted_file(root: str, path: str) -> ConflictedFile:
    base = _stage_blob(root, STAGE_BASE, path)
    ours = _stage_blob(root, STAGE_OURS, path)
    theirs = _stage_blob(root, STAGE_THEIRS, path)
    working = _read_working(root, path)

    hunks = parse_hunks(working) if working is not None else []

    note = ""
    if working is None and os.path.exists(os.path.join(root, path)):
        note = "binary or non-UTF-8 file; textual conflict context unavailable"
    elif base is None and ours is not None and theirs is not None:
        note = "add/add conflict: both sides added this file (no common ancestor)"
    elif ours is None and theirs is not None:
        note = "delete/modify conflict: deleted on our side, modified on theirs"
    elif theirs is None and ours is not None:
        note = "modify/delete conflict: modified on our side, deleted on theirs"

    return ConflictedFile(
        path=path,
        hunks=hunks,
        base_blob=base,
        ours_blob=ours,
        theirs_blob=theirs,
        working_text=working,
        note=note,
    )


def load_all(root: str) -> List[ConflictedFile]:
    return [load_conflicted_file(root, p) for p in unmerged_paths(root)]
