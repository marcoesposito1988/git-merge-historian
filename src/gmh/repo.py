"""Repository state: which operation is in progress and what ours/theirs mean.

The trickiest part of conflict resolution for an agent is *orientation*: during
a rebase, "ours" (index stage 2) is the branch you are replaying onto, and
"theirs" (stage 3) is your own commit being replayed -- the opposite of what
most people assume. We detect the operation and spell out the orientation
explicitly so the agent never guesses.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from .gitcmd import GitError, git_ok, git_text


@dataclass
class RepoState:
    root: str            # absolute worktree root
    git_dir: str         # absolute .git dir (may be a worktree gitdir)
    operation: str       # "merge" | "rebase" | "cherry-pick" | "revert" | "none"
    ours_rev: str        # revision for stage 2 (usually HEAD)
    theirs_rev: Optional[str]   # revision for stage 3 (the incoming commit)
    ours_label: str      # human description of the "ours" side
    theirs_label: str    # human description of the "theirs" side
    merge_base: Optional[str]   # common-ancestor commit, best effort
    orientation: str     # one-paragraph explanation for the agent

    @property
    def in_conflict_operation(self) -> bool:
        return self.operation != "none"


def _read_head_file(git_dir: str, name: str) -> Optional[str]:
    path = os.path.join(git_dir, name)
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        first = fh.readline().strip()
    return first or None


def _current_branch(root: str) -> str:
    ref = git_text(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=root, check=False).strip()
    if ref:
        return ref
    short = git_text(["rev-parse", "--short", "HEAD"], cwd=root, check=False).strip()
    return "detached@{}".format(short) if short else "detached HEAD"


def _short(root: str, rev: Optional[str]) -> Optional[str]:
    if not rev:
        return None
    out = git_text(["rev-parse", "--short", rev], cwd=root, check=False).strip()
    return out or rev


def _subject(root: str, rev: Optional[str]) -> str:
    if not rev:
        return ""
    return git_text(["log", "-1", "--format=%s", rev], cwd=root, check=False).strip()


def detect(cwd: Optional[str] = None) -> RepoState:
    """Inspect the repository at ``cwd`` and return its :class:`RepoState`."""
    root = git_text(["rev-parse", "--show-toplevel"], cwd=cwd).strip()
    if not root:
        raise GitError(["rev-parse", "--show-toplevel"], 1, "not a git repository")
    git_dir = git_text(["rev-parse", "--absolute-git-dir"], cwd=root).strip()

    branch = _current_branch(root)
    ours_rev = "HEAD"

    # Operation detection, in priority order.
    if os.path.isfile(os.path.join(git_dir, "MERGE_HEAD")):
        operation = "merge"
        theirs_rev = _read_head_file(git_dir, "MERGE_HEAD")
    elif os.path.isfile(os.path.join(git_dir, "CHERRY_PICK_HEAD")):
        operation = "cherry-pick"
        theirs_rev = _read_head_file(git_dir, "CHERRY_PICK_HEAD")
    elif os.path.isfile(os.path.join(git_dir, "REVERT_HEAD")):
        operation = "revert"
        theirs_rev = _read_head_file(git_dir, "REVERT_HEAD")
    elif os.path.isdir(os.path.join(git_dir, "rebase-merge")) or os.path.isdir(
        os.path.join(git_dir, "rebase-apply")
    ):
        operation = "rebase"
        theirs_rev = (
            _read_head_file(git_dir, "REBASE_HEAD")
            or _read_head_file(git_dir, os.path.join("rebase-merge", "stopped-sha"))
            or _read_head_file(git_dir, os.path.join("rebase-apply", "original-commit"))
        )
    else:
        operation = "none"
        theirs_rev = None

    # Best-effort common ancestor for history ranges. Content-wise the true base
    # is index stage :1: (handled in conflicts.py); this is for `base..side` logs.
    merge_base: Optional[str] = None
    if theirs_rev:
        mb = git_text(["merge-base", "HEAD", theirs_rev], cwd=root, check=False).strip()
        merge_base = mb or None

    ours_short = _short(root, ours_rev)
    theirs_short = _short(root, theirs_rev)
    theirs_subj = _subject(root, theirs_rev)

    ours_label, theirs_label, orientation = _labels(
        operation, branch, ours_short, theirs_short, theirs_subj
    )

    return RepoState(
        root=root,
        git_dir=git_dir,
        operation=operation,
        ours_rev=ours_rev,
        theirs_rev=theirs_rev,
        ours_label=ours_label,
        theirs_label=theirs_label,
        merge_base=merge_base,
        orientation=orientation,
    )


def _labels(operation, branch, ours_short, theirs_short, theirs_subj):
    """Return (ours_label, theirs_label, orientation) for the operation."""
    they = theirs_short or "?"
    subj = ' "{}"'.format(theirs_subj) if theirs_subj else ""

    if operation == "merge":
        ours = "HEAD (current branch '{}', {})".format(branch, ours_short)
        theirs = "MERGE_HEAD (branch being merged in, {})".format(they)
        note = (
            "This is a MERGE. 'ours' is your current branch '{b}'; 'theirs' is the "
            "branch being merged into it. Both sides are peers -- prefer keeping "
            "the intent of both.".format(b=branch)
        )
    elif operation == "rebase":
        ours = "stage 2 = the rebase target / already-replayed work ({})".format(ours_short)
        theirs = "stage 3 = YOUR commit being replayed ({}{})".format(they, subj)
        note = (
            "This is a REBASE, so the sides are SWAPPED from intuition: 'ours' "
            "(stage 2) is the branch you are rebasing ONTO plus any commits already "
            "replayed; 'theirs' (stage 3) is your own commit currently being "
            "replayed. When you 'keep theirs' you keep YOUR change."
        )
    elif operation == "cherry-pick":
        ours = "HEAD (current branch '{}', {})".format(branch, ours_short)
        theirs = "the commit being cherry-picked ({}{})".format(they, subj)
        note = (
            "This is a CHERRY-PICK. 'ours' is the current branch; 'theirs' is the "
            "commit being applied onto it."
        )
    elif operation == "revert":
        ours = "HEAD (current branch '{}', {})".format(branch, ours_short)
        theirs = "the commit being reverted ({}{})".format(they, subj)
        note = (
            "This is a REVERT. 'ours' is the current branch; 'theirs' represents "
            "the state that undoes the reverted commit."
        )
    else:
        ours = "HEAD (current branch '{}')".format(branch)
        theirs = "n/a"
        note = "No merge/rebase/cherry-pick/revert is currently in progress."
    return ours, theirs, note
