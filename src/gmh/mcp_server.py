"""MCP server exposing git-merge-historian to any MCP-capable agent.

Run with ``gmh-mcp`` (stdio transport). Requires the optional ``mcp`` extra:

    pipx install "git-merge-historian[mcp]"
    uvx --from "git-merge-historian[mcp]" gmh-mcp

All tools take an optional ``repo`` path; if omitted they use the server's
current working directory, which MCP clients set to the open project.
"""

from __future__ import annotations

import sys
from typing import List, Optional

from . import conflicts as C
from . import context as X
from . import history as H
from .guidance import methodology
from .repo import detect
from .resolve import ResolveError, apply_resolution


def _require_mcp():
    try:
        from mcp.server.fastmcp import FastMCP  # type: ignore
        return FastMCP
    except Exception as exc:  # pragma: no cover
        sys.stderr.write(
            "gmh-mcp needs the 'mcp' package. Install with:\n"
            "  pipx install \"git-merge-historian[mcp]\"\n"
            "  # or: uvx --from \"git-merge-historian[mcp]\" gmh-mcp\n"
            "Underlying import error: {}\n".format(exc)
        )
        raise SystemExit(2)


def build_server():
    FastMCP = _require_mcp()
    mcp = FastMCP(
        "git-merge-historian",
        instructions=(
            "Tools for resolving in-progress git merge/rebase/cherry-pick "
            "conflicts using file history and line-level blame. Start with "
            "list_conflicts, then gather_context for each file. Read the "
            "'resolve_conflicts' prompt for the full methodology."
        ),
    )

    @mcp.tool()
    def list_conflicts(repo: Optional[str] = None) -> str:
        """List conflicted files and explain the ours/theirs orientation.

        Always call this first. It reports the operation (merge/rebase/
        cherry-pick/revert) and warns when sides are swapped (rebase)."""
        state = detect(cwd=repo)
        files = C.unmerged_paths(state.root)
        header = X.render_header_md(state)
        if not files:
            return header + "\nNo conflicted files."
        listing = "\n".join("- {}".format(f) for f in files)
        return "{}\nConflicted files ({}):\n{}".format(header, len(files), listing)

    @mcp.tool()
    def gather_context(
        file: Optional[str] = None,
        repo: Optional[str] = None,
        include_diffs: bool = False,
        include_blobs: bool = False,
    ) -> str:
        """Full history-aware context for one file (or all conflicted files).

        For each conflict hunk: base/ours/theirs text, the commits that
        introduced each side's lines, per-side file history since the merge
        base, and other files those commits touched. This is the primary tool.

        Set include_diffs to inline the related commits' diffs (verbose);
        include_blobs to append the complete base/ours/theirs file versions."""
        state = detect(cwd=repo)
        paths = [file] if file else C.unmerged_paths(state.root)
        cfs = [C.load_conflicted_file(state.root, p) for p in paths]
        fcs = [X.build_file_context(state, cf) for cf in cfs]
        return X.render_markdown(state, fcs, include_blobs=include_blobs,
                                 include_diffs=include_diffs)

    @mcp.tool()
    def get_file_history(file: str, side: str = "both",
                         repo: Optional[str] = None, limit: int = 20) -> str:
        """Commit history of a file on 'ours', 'theirs', or 'both' sides."""
        state = detect(cwd=repo)
        sides = ["ours", "theirs"] if side == "both" else [side]
        out: List[str] = []
        for s in sides:
            label = state.ours_label if s == "ours" else state.theirs_label
            out.append("## {} history of {} ({})".format(s, file, label))
            for c in H.file_history(state, file, s, limit):
                out.append("- `{}` {} -- {} ({})".format(
                    c.short, c.subject, c.author, c.date))
        return "\n".join(out)

    @mcp.tool()
    def get_commit(sha: str, repo: Optional[str] = None,
                   with_diff: bool = True, file: Optional[str] = None) -> str:
        """Show a commit: metadata, all files it touched, and (optionally) diff.

        Use this to understand *why* a side's lines exist, and to inspect the
        sibling files a change depended on. Pass file to limit the diff."""
        state = detect(cwd=repo)
        meta, files, diff = H.commit_detail(state.root, sha, with_diff=with_diff,
                                            path=file)
        if meta is None:
            return "No such commit: {}".format(sha)
        out = ["# {} {}".format(meta.short, meta.subject),
               "author {} | date {}".format(meta.author, meta.date), "", "Files:"]
        for f in files:
            delta = ("(+{}/-{})".format(f.added, f.deleted)
                     if f.added is not None and f.deleted is not None else "")
            out.append("- {} `{}` {}".format(f.status, f.path, delta))
        if with_diff and diff.strip():
            out += ["", "```diff", diff.rstrip("\n"), "```"]
        return "\n".join(out)

    @mcp.tool()
    def apply_resolution_tool(
        file: str,
        content: str,
        repo: Optional[str] = None,
        direct: bool = False,
        force: bool = False,
        allow_markers: bool = False,
    ) -> str:
        """Apply a resolution for a conflicted file.

        direct=False (default): writes a '<file>.gmh-resolved' sidecar for
        review; nothing is staged. direct=True: overwrites the working-tree
        file and stages it, refusing if the tree has unrelated unstaged changes
        unless force=True. Leftover conflict markers are rejected unless
        allow_markers=True."""
        state = detect(cwd=repo)
        try:
            res = apply_resolution(state, file, content, direct=direct,
                                   force=force, allow_residual_markers=allow_markers)
        except ResolveError as exc:
            return "ERROR: {}".format(exc)
        if res.mode == "proposal":
            return ("Wrote proposal to {} (nothing staged). Diff it against the "
                    "working file to review.".format(res.written_to))
        return "Applied to {}{}.".format(
            res.written_to, " and staged" if res.staged else "")

    @mcp.prompt()
    def resolve_conflicts() -> str:
        """The full history-aware conflict-resolution methodology."""
        return methodology()

    return mcp


def main(argv: Optional[List[str]] = None) -> int:
    server = build_server()
    server.run()  # stdio transport
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
