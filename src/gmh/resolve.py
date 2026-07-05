"""Apply a conflict resolution to a file.

Two modes:

* **proposal** (default) -- write the resolved content to a sidecar file
  ``<path>.gmh-resolved`` and return its path. Nothing in the working tree or
  index is touched; the agent (and user) can diff/review before adopting it.
* **direct** -- overwrite the working-tree file and ``git add`` it. This
  refuses to run when the working tree is "not clean" (see
  :func:`working_tree_blockers`) unless ``force=True``.

"Not clean", for direct mode, means: a *tracked* file has unstaged
modifications and is **not** itself one of the conflicted files. That is the
real hazard -- clobbering in-progress manual edits. The normal mid-merge state
(conflicted files unmerged, cleanly-merged files staged, untracked files
present) is allowed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional

from .conflicts import unmerged_paths
from .gitcmd import git_text
from .repo import RepoState

SIDECAR_SUFFIX = ".gmh-resolved"


class ResolveError(RuntimeError):
    pass


@dataclass
class ResolveResult:
    path: str
    mode: str            # "proposal" | "direct"
    written_to: str      # sidecar path or the file itself
    staged: bool
    still_has_markers: bool


def _porcelain(root: str) -> List[str]:
    # -z would be safer for odd paths; line mode is fine for the status check
    # we do here (we only inspect status codes, not act on the paths).
    return git_text(["status", "--porcelain"], cwd=root).split("\n")


def working_tree_blockers(state: RepoState) -> List[str]:
    """Return tracked files with unstaged edits that are not conflicted.

    An empty list means direct-apply is safe.
    """
    conflicted = set(unmerged_paths(state.root))
    blockers: List[str] = []
    for line in _porcelain(state.root):
        if len(line) < 4:
            continue
        x, y = line[0], line[1]  # index status, worktree status
        path = line[3:]
        # Rename entries look like "R  old -> new"; take the destination.
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if path in conflicted:
            continue          # that's what we're resolving
        if x == "?" and y == "?":
            continue          # untracked files are harmless
        if y in ("M", "D"):   # unstaged modification/deletion to a tracked file
            blockers.append(path)
    return blockers


def _has_conflict_markers(text: str) -> bool:
    return any(
        line.startswith(("<<<<<<<", "=======", ">>>>>>>"))
        for line in text.split("\n")
    )


def apply_resolution(
    state: RepoState,
    path: str,
    content: str,
    direct: bool = False,
    force: bool = False,
    stage: bool = True,
    allow_residual_markers: bool = False,
) -> ResolveResult:
    """Apply ``content`` as the resolution of conflicted ``path``."""
    conflicted = unmerged_paths(state.root)
    if path not in conflicted:
        raise ResolveError(
            "'{}' is not currently an unmerged/conflicted file. "
            "Conflicted files: {}".format(
                path, ", ".join(conflicted) or "(none)")
        )

    residual = _has_conflict_markers(content)
    if residual and not allow_residual_markers:
        raise ResolveError(
            "Proposed content for '{}' still contains conflict markers "
            "(<<<<<<< / ======= / >>>>>>>). Resolve them or pass "
            "allow_residual_markers/--allow-markers to override.".format(path)
        )

    if not content.endswith("\n"):
        content += "\n"  # keep POSIX newline-at-eof

    if not direct:
        sidecar = os.path.join(state.root, path + SIDECAR_SUFFIX)
        os.makedirs(os.path.dirname(sidecar) or state.root, exist_ok=True)
        with open(sidecar, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        return ResolveResult(path=path, mode="proposal", written_to=sidecar,
                             staged=False, still_has_markers=residual)

    # direct mode
    blockers = working_tree_blockers(state)
    if blockers and not force:
        raise ResolveError(
            "Refusing direct apply: the working tree is not clean. These "
            "tracked files have unstaged changes and are not part of the "
            "conflict: {}. Commit/stash them, resolve via proposal mode, or "
            "pass force/--force.".format(", ".join(blockers))
        )

    full = os.path.join(state.root, path)
    with open(full, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)
    staged = False
    if stage:
        git_text(["add", "--", path], cwd=state.root)
        staged = True
    return ResolveResult(path=path, mode="direct", written_to=full,
                         staged=staged, still_has_markers=residual)


def read_content(source: Optional[str]) -> str:
    """Read resolution content from a file path, or '-' / None for stdin."""
    import sys
    if source in (None, "-"):
        return sys.stdin.read()
    with open(source, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()
