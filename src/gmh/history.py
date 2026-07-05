"""File history, line-level blame, and the related commits behind a conflict.

This is the part that a plain agent gets wrong or spends many tool calls on:
mapping the *conflicting lines* on each side back to the commits that wrote
them, then surfacing the other files those commits touched.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .conflicts import ConflictedFile, Hunk
from .gitcmd import git_lines, git_text
from .repo import RepoState

_SEP = "\x1f"  # unit separator; safe field delimiter for --format


def _epoch_to_date(value: str) -> str:
    """Convert a git blame 'author-time' epoch string to YYYY-MM-DD (UTC)."""
    try:
        import time
        return time.strftime("%Y-%m-%d", time.gmtime(int(value)))
    except (ValueError, OSError):
        return value


@dataclass
class Commit:
    sha: str
    short: str
    author: str
    date: str
    subject: str


@dataclass
class FileChange:
    path: str
    status: str        # A/M/D/R...
    added: Optional[int] = None
    deleted: Optional[int] = None


@dataclass
class RelatedCommit:
    commit: Commit
    files: List[FileChange] = field(default_factory=list)
    reason: str = ""   # why this commit is relevant (blame/history side)

    def other_files(self, conflicted_path: str) -> List[FileChange]:
        return [f for f in self.files if f.path != conflicted_path]


def _parse_log(root: str, revrange: List[str], path: str, limit: int) -> List[Commit]:
    fmt = _SEP.join(["%H", "%h", "%an", "%ad", "%s"])
    args = [
        "log",
        f"--max-count={limit}",
        f"--format={fmt}",
        "--date=short",
        "--no-color",
        *revrange,
        "--",
        path,
    ]
    commits: List[Commit] = []
    for line in git_lines(args, cwd=root):
        parts = line.split(_SEP)
        if len(parts) == 5:
            commits.append(Commit(*parts))
    return commits


def file_history(state: RepoState, path: str, side: str, limit: int = 15) -> List[Commit]:
    """History of ``path`` on one side, bounded to commits since the merge base."""
    if side == "ours":
        rev = state.ours_rev
    elif side == "theirs":
        rev = state.theirs_rev
    else:
        raise ValueError("side must be 'ours' or 'theirs'")
    if not rev:
        return []
    if state.merge_base:
        revrange = [f"{state.merge_base}..{rev}"]
    else:
        revrange = [rev]
    return _parse_log(state.root, revrange, path, limit)


def _locate_block(blob: Optional[str], block: List[str]) -> Optional[Tuple[int, int]]:
    """Find where ``block`` appears in ``blob``; return 1-based (start, end)."""
    if not blob or not block:
        return None
    hay = blob.split("\n")
    n = len(block)
    for i in range(0, len(hay) - n + 1):
        if hay[i : i + n] == block:
            return (i + 1, i + n)
    return None


def _blame_range(root: str, rev: str, path: str, start: int, end: int) -> List[Commit]:
    """Blame lines [start, end] of ``path`` at ``rev``; return distinct commits."""
    args = ["blame", "--porcelain", "-L", f"{start},{end}", rev, "--", path]
    out = git_text(args, cwd=root, check=False)
    commits: Dict[str, Commit] = {}
    order: List[str] = []
    cur_sha: Optional[str] = None
    fields: Dict[str, Dict[str, str]] = {}
    for line in out.split("\n"):
        if not line:
            continue
        head = line.split(" ")
        token = head[0]
        if len(token) == 40 and all(c in "0123456789abcdef" for c in token):
            cur_sha = token
            fields.setdefault(cur_sha, {})
            if cur_sha not in order:
                order.append(cur_sha)
        elif cur_sha is not None:
            if line.startswith("author "):
                fields[cur_sha]["author"] = line[len("author ") :]
            elif line.startswith("author-time "):
                fields[cur_sha]["date"] = line[len("author-time ") :]
            elif line.startswith("summary "):
                fields[cur_sha]["summary"] = line[len("summary ") :]
    for sha in order:
        f = fields.get(sha, {})
        commits[sha] = Commit(
            sha=sha,
            short=sha[:9],
            author=f.get("author", ""),
            date=_epoch_to_date(f.get("date", "")),
            subject=f.get("summary", ""),
        )
    return [commits[s] for s in order]


def blame_hunk(state: RepoState, cf: ConflictedFile, hunk: Hunk) -> Dict[str, List[Commit]]:
    """Return {'ours': [...], 'theirs': [...]} commits behind a hunk's lines."""
    result: Dict[str, List[Commit]] = {"ours": [], "theirs": []}
    if state.ours_rev and cf.ours_blob is not None and hunk.ours:
        loc = _locate_block(cf.ours_blob, hunk.ours)
        if loc:
            result["ours"] = _blame_range(state.root, state.ours_rev, cf.path, *loc)
    if state.theirs_rev and cf.theirs_blob is not None and hunk.theirs:
        loc = _locate_block(cf.theirs_blob, hunk.theirs)
        if loc:
            result["theirs"] = _blame_range(state.root, state.theirs_rev, cf.path, *loc)
    return result


def _commit_files(root: str, sha: str) -> List[FileChange]:
    """Files touched by ``sha`` with added/deleted counts (numstat + status)."""
    status: Dict[str, str] = {}
    for line in git_lines(
        ["show", "--no-color", "--format=", "--name-status", "-M", sha], cwd=root
    ):
        parts = line.split("\t")
        if len(parts) >= 2:
            status[parts[-1]] = parts[0][0]  # first char: A/M/D/R
    changes: List[FileChange] = []
    for line in git_lines(
        ["show", "--no-color", "--format=", "--numstat", "-M", sha], cwd=root
    ):
        parts = line.split("\t")
        if len(parts) >= 3:
            add = None if parts[0] == "-" else int(parts[0])
            dele = None if parts[1] == "-" else int(parts[1])
            path = parts[2]
            changes.append(FileChange(path=path, status=status.get(path, "M"),
                                      added=add, deleted=dele))
    return changes


def commit_meta(root: str, sha: str) -> Optional[Commit]:
    fmt = _SEP.join(["%H", "%h", "%an", "%ad", "%s"])
    out = git_text(["show", "-s", f"--format={fmt}", "--date=short", sha],
                   cwd=root, check=False).strip()
    if not out:
        return None
    parts = out.split(_SEP)
    return Commit(*parts) if len(parts) == 5 else None


def commit_detail(root: str, sha: str, with_diff: bool = False,
                  path: Optional[str] = None) -> Tuple[Optional[Commit], List[FileChange], str]:
    meta = commit_meta(root, sha)
    files = _commit_files(root, sha)
    diff = ""
    if with_diff:
        args = ["show", "--no-color", f"--format={_SEP}", "-M", sha]
        if path:
            args += ["--", path]
        diff = git_text(args, cwd=root, check=False)
        # strip the format sentinel line we injected
        diff = diff.replace(_SEP + "\n", "", 1).lstrip("\n")
    return meta, files, diff


def related_commits(state: RepoState, cf: ConflictedFile,
                    per_side_history: int = 8) -> List[RelatedCommit]:
    """Collect commits relevant to this file's conflict, with their file lists.

    Sources, in order: blame of each hunk (both sides) then recent file history
    on each side. Deduplicated by sha; the first-seen reason is kept.
    """
    reasons: Dict[str, str] = {}
    order: List[str] = []

    def add(sha: str, reason: str) -> None:
        if sha not in reasons:
            reasons[sha] = reason
            order.append(sha)

    for hunk in cf.hunks:
        blame = blame_hunk(state, cf, hunk)
        for c in blame["ours"]:
            add(c.sha, f"introduced ours-lines of hunk {hunk.index}")
        for c in blame["theirs"]:
            add(c.sha, f"introduced theirs-lines of hunk {hunk.index}")

    for c in file_history(state, cf.path, "ours", per_side_history):
        add(c.sha, "recent history on ours")
    for c in file_history(state, cf.path, "theirs", per_side_history):
        add(c.sha, "recent history on theirs")

    related: List[RelatedCommit] = []
    for sha in order:
        meta, files, _ = commit_detail(state.root, sha, with_diff=False)
        if meta is None:
            continue
        related.append(RelatedCommit(commit=meta, files=files, reason=reasons[sha]))
    return related


def rank_cochanged_files(related: List[RelatedCommit], conflicted_path: str,
                         limit: int = 12) -> List[Tuple[str, int]]:
    """Other files that co-changed with the conflicted file, by commit count."""
    counts: Dict[str, int] = {}
    for rc in related:
        for fc in rc.other_files(conflicted_path):
            counts[fc.path] = counts.get(fc.path, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked[:limit]
