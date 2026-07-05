"""Assemble and render the conflict-context bundle (markdown or JSON)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from . import conflicts as C
from . import history as H
from .repo import RepoState


@dataclass
class HunkContext:
    hunk: C.Hunk
    ours_commits: List[H.Commit] = field(default_factory=list)
    theirs_commits: List[H.Commit] = field(default_factory=list)


@dataclass
class FileContext:
    path: str
    note: str
    hunks: List[HunkContext]
    ours_history: List[H.Commit]
    theirs_history: List[H.Commit]
    related: List[H.RelatedCommit]
    cochanged: List[Tuple[str, int]]
    base_blob: Optional[str] = None
    ours_blob: Optional[str] = None
    theirs_blob: Optional[str] = None


def build_file_context(state: RepoState, cf: C.ConflictedFile,
                       history_limit: int = 15) -> FileContext:
    hunk_ctx: List[HunkContext] = []
    for hunk in cf.hunks:
        blame = H.blame_hunk(state, cf, hunk)
        hunk_ctx.append(HunkContext(hunk=hunk,
                                    ours_commits=blame["ours"],
                                    theirs_commits=blame["theirs"]))
    related = H.related_commits(state, cf)
    return FileContext(
        path=cf.path,
        note=cf.note,
        hunks=hunk_ctx,
        ours_history=H.file_history(state, cf.path, "ours", history_limit),
        theirs_history=H.file_history(state, cf.path, "theirs", history_limit),
        related=related,
        cochanged=H.rank_cochanged_files(related, cf.path),
        base_blob=cf.base_blob,
        ours_blob=cf.ours_blob,
        theirs_blob=cf.theirs_blob,
    )


# --------------------------------------------------------------------------- #
# Markdown rendering (default; optimised for an agent to read)
# --------------------------------------------------------------------------- #

def _commit_line(c: H.Commit) -> str:
    who = " -- {}".format(c.author) if c.author else ""
    when = " ({})".format(c.date) if c.date else ""
    return "- `{}` {}{}{}".format(c.short, c.subject, who, when)


def _fence(text: Optional[str]) -> str:
    if text is None:
        return "_(absent on this side)_"
    if text == "":
        return "_(empty)_"
    return "```\n{}\n```".format(text)


def render_header_md(state: RepoState) -> str:
    lines = ["# git-merge-historian conflict context", ""]
    lines.append("**Operation:** {}".format(state.operation))
    lines.append("**Ours (stage 2):** {}".format(state.ours_label))
    lines.append("**Theirs (stage 3):** {}".format(state.theirs_label))
    if state.merge_base:
        lines.append("**Merge base:** `{}`".format(state.merge_base[:9]))
    lines.append("")
    lines.append("> {}".format(state.orientation))
    lines.append("")
    return "\n".join(lines)


def render_file_md(fc: FileContext, include_blobs: bool = False,
                   include_diffs: bool = False, state: Optional[RepoState] = None) -> str:
    out: List[str] = []
    out.append("## `{}`".format(fc.path))
    if fc.note:
        out.append("")
        out.append("**Note:** {}".format(fc.note))
    out.append("")

    if fc.hunks:
        out.append("### Conflict hunks ({})".format(len(fc.hunks)))
        for hc in fc.hunks:
            h = hc.hunk
            out.append("")
            out.append("#### Hunk {} (working lines {}-{})".format(
                h.index, h.start_line, h.end_line))
            out.append("")
            out.append("_Ours:_")
            out.append(_fence(h.ours_text()))
            if h.base is not None:
                out.append("_Base:_")
                out.append(_fence(h.base_text()))
            out.append("_Theirs:_")
            out.append(_fence(h.theirs_text()))
            if hc.ours_commits:
                out.append("")
                out.append("_Ours lines introduced by:_")
                out.extend(_commit_line(c) for c in hc.ours_commits)
            if hc.theirs_commits:
                out.append("")
                out.append("_Theirs lines introduced by:_")
                out.extend(_commit_line(c) for c in hc.theirs_commits)
    else:
        out.append("_No conflict markers found in the working tree "
                   "(structural conflict -- see note above)._")

    out.append("")
    out.append("### File history since merge base")
    out.append("")
    out.append("_Ours:_")
    out.extend([_commit_line(c) for c in fc.ours_history] or ["- _(none)_"])
    out.append("")
    out.append("_Theirs:_")
    out.extend([_commit_line(c) for c in fc.theirs_history] or ["- _(none)_"])

    if fc.cochanged:
        out.append("")
        out.append("### Files that co-changed with this one")
        out.append("")
        for path, n in fc.cochanged:
            out.append("- `{}` (in {} related commit{})".format(
                path, n, "s" if n != 1 else ""))

    if fc.related:
        out.append("")
        out.append("### Related commits (and the files they touched)")
        for rc in fc.related:
            c = rc.commit
            out.append("")
            out.append("- `{}` {} -- _{}_".format(c.short, c.subject, rc.reason))
            for fchg in rc.files:
                delta = ""
                if fchg.added is not None and fchg.deleted is not None:
                    delta = " (+{}/-{})".format(fchg.added, fchg.deleted)
                marker = " **<- conflicted file**" if fchg.path == fc.path else ""
                out.append("    - {} `{}`{}{}".format(
                    fchg.status, fchg.path, delta, marker))
            if include_diffs and state is not None:
                _, _, diff = H.commit_detail(state.root, c.sha, with_diff=True,
                                             path=fc.path)
                if diff.strip():
                    out.append("")
                    out.append("    <details><summary>diff of `{}` in `{}`</summary>"
                               .format(fc.path, c.short))
                    out.append("")
                    out.append("```diff")
                    out.append(diff.rstrip("\n"))
                    out.append("```")
                    out.append("")
                    out.append("    </details>")

    if include_blobs:
        out.append("")
        out.append("### Full file versions")
        out.append("")
        out.append("_Base:_")
        out.append(_fence(fc.base_blob))
        out.append("_Ours:_")
        out.append(_fence(fc.ours_blob))
        out.append("_Theirs:_")
        out.append(_fence(fc.theirs_blob))

    out.append("")
    return "\n".join(out)


def render_markdown(state: RepoState, files: List[FileContext],
                    include_blobs: bool = False, include_diffs: bool = False) -> str:
    if not files:
        return (render_header_md(state)
                + "\nNo conflicted files. Nothing to resolve.\n")
    parts = [render_header_md(state)]
    for fc in files:
        parts.append(render_file_md(fc, include_blobs, include_diffs, state))
    return "\n".join(parts)


# --------------------------------------------------------------------------- #
# JSON rendering (for programmatic consumers)
# --------------------------------------------------------------------------- #

def _fc_to_dict(fc: FileContext, include_blobs: bool) -> Dict[str, Any]:
    d: Dict[str, Any] = {
        "path": fc.path,
        "note": fc.note,
        "hunks": [
            {
                "index": hc.hunk.index,
                "start_line": hc.hunk.start_line,
                "end_line": hc.hunk.end_line,
                "ours": hc.hunk.ours,
                "base": hc.hunk.base,
                "theirs": hc.hunk.theirs,
                "ours_commits": [asdict(c) for c in hc.ours_commits],
                "theirs_commits": [asdict(c) for c in hc.theirs_commits],
            }
            for hc in fc.hunks
        ],
        "ours_history": [asdict(c) for c in fc.ours_history],
        "theirs_history": [asdict(c) for c in fc.theirs_history],
        "cochanged_files": [{"path": p, "count": n} for p, n in fc.cochanged],
        "related_commits": [
            {
                "commit": asdict(rc.commit),
                "reason": rc.reason,
                "files": [asdict(f) for f in rc.files],
            }
            for rc in fc.related
        ],
    }
    if include_blobs:
        d["base_blob"] = fc.base_blob
        d["ours_blob"] = fc.ours_blob
        d["theirs_blob"] = fc.theirs_blob
    return d


def render_json(state: RepoState, files: List[FileContext],
                include_blobs: bool = False) -> str:
    payload = {
        "operation": state.operation,
        "ours_label": state.ours_label,
        "theirs_label": state.theirs_label,
        "orientation": state.orientation,
        "merge_base": state.merge_base,
        "ours_rev": state.ours_rev,
        "theirs_rev": state.theirs_rev,
        "files": [_fc_to_dict(fc, include_blobs) for fc in files],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)
