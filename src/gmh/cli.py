"""``gmh`` command-line interface."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
from . import conflicts as C
from . import context as X
from . import history as H
from .gitcmd import GitError
from .guidance import methodology
from .repo import RepoState, detect
from .resolve import ResolveError, apply_resolution, read_content, working_tree_blockers


def _die(msg: str, code: int = 1) -> "int":
    print("gmh: {}".format(msg), file=sys.stderr)
    return code


def _state(args) -> RepoState:
    return detect(cwd=args.repo)


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #

def cmd_conflicts(args) -> int:
    state = _state(args)
    files = C.unmerged_paths(state.root)
    if args.json:
        import json
        print(json.dumps({
            "operation": state.operation,
            "ours_label": state.ours_label,
            "theirs_label": state.theirs_label,
            "orientation": state.orientation,
            "merge_base": state.merge_base,
            "files": files,
        }, indent=2, ensure_ascii=False))
        return 0
    print(X.render_header_md(state))
    if not files:
        print("No conflicted files.")
        return 0
    print("Conflicted files ({}):".format(len(files)))
    for f in files:
        print("  - {}".format(f))
    return 0


def _selected_files(state: RepoState, requested: Optional[List[str]]) -> List[C.ConflictedFile]:
    all_paths = C.unmerged_paths(state.root)
    if not requested:
        paths = all_paths
    else:
        unknown = [p for p in requested if p not in all_paths]
        if unknown:
            raise ResolveError("not conflicted: {} (conflicted: {})".format(
                ", ".join(unknown), ", ".join(all_paths) or "none"))
        paths = requested
    return [C.load_conflicted_file(state.root, p) for p in paths]


def cmd_context(args) -> int:
    state = _state(args)
    cfs = _selected_files(state, args.file)
    fcs = [X.build_file_context(state, cf, history_limit=args.max_history) for cf in cfs]
    if args.format == "json":
        print(X.render_json(state, fcs, include_blobs=args.blobs))
    else:
        print(X.render_markdown(state, fcs, include_blobs=args.blobs,
                                include_diffs=args.diffs))
    return 0


def cmd_show(args) -> int:
    state = _state(args)
    cf = C.load_conflicted_file(state.root, args.file)
    fc = X.build_file_context(state, cf, history_limit=0)
    print(X.render_header_md(state))
    print(X.render_file_md(fc, include_blobs=args.blobs, include_diffs=False, state=state))
    return 0


def cmd_history(args) -> int:
    state = _state(args)
    sides = ["ours", "theirs"] if args.side == "both" else [args.side]
    for side in sides:
        label = state.ours_label if side == "ours" else state.theirs_label
        print("# {} history of {} ({})".format(side, args.file, label))
        for c in H.file_history(state, args.file, side, args.max_history):
            print("  {} {} -- {} ({})".format(c.short, c.subject, c.author, c.date))
        print()
    return 0


def cmd_commit(args) -> int:
    state = _state(args)
    meta, files, diff = H.commit_detail(state.root, args.sha,
                                        with_diff=args.diff, path=args.file)
    if meta is None:
        return _die("no such commit: {}".format(args.sha))
    print("commit {}  {}".format(meta.short, meta.subject))
    print("author {}  date {}".format(meta.author, meta.date))
    print("files:")
    for f in files:
        delta = ""
        if f.added is not None and f.deleted is not None:
            delta = " (+{}/-{})".format(f.added, f.deleted)
        print("  {} {}{}".format(f.status, f.path, delta))
    if args.diff and diff.strip():
        print()
        print(diff.rstrip("\n"))
    return 0


def cmd_resolve(args) -> int:
    state = _state(args)
    content = read_content(args.from_)
    try:
        res = apply_resolution(
            state, args.file, content,
            direct=args.direct, force=args.force,
            allow_residual_markers=args.allow_markers,
        )
    except ResolveError as exc:
        return _die(str(exc))
    if res.mode == "proposal":
        print("Wrote proposal to {} (nothing staged).".format(res.written_to))
        print("Review it, e.g.:  git diff --no-index -- {} {}".format(
            args.file, res.written_to))
    else:
        print("Applied resolution to {}{}.".format(
            res.written_to, " and staged it" if res.staged else ""))
    return 0


def cmd_check(args) -> int:
    """Report whether direct-apply would be blocked by an unclean tree."""
    state = _state(args)
    blockers = working_tree_blockers(state)
    if not blockers:
        print("Working tree is clean for direct apply.")
        return 0
    print("Direct apply would be blocked by unstaged changes to:")
    for b in blockers:
        print("  - {}".format(b))
    return 1


def cmd_guide(args) -> int:
    print(methodology())
    return 0


# --------------------------------------------------------------------------- #
# parser
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gmh",
        description="git-merge-historian: history-aware context for resolving "
                    "git merge/rebase/cherry-pick conflicts.",
    )
    p.add_argument("--version", action="version", version="gmh {}".format(__version__))
    p.add_argument("-C", "--repo", default=None, metavar="PATH",
                   help="run as if git was started in PATH (default: cwd)")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("conflicts", help="list conflicted files + orientation")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_conflicts)

    sp = sub.add_parser("context", help="full history-aware context bundle "
                                        "(the primary command)")
    sp.add_argument("file", nargs="*", help="specific file(s); default: all")
    sp.add_argument("--format", choices=["md", "json"], default="md")
    sp.add_argument("--diffs", action="store_true",
                    help="inline diffs of related commits (verbose)")
    sp.add_argument("--blobs", action="store_true",
                    help="include full base/ours/theirs file versions")
    sp.add_argument("--max-history", type=int, default=15)
    sp.set_defaults(func=cmd_context)

    sp = sub.add_parser("show", help="show one file's conflict hunks + blame")
    sp.add_argument("file")
    sp.add_argument("--blobs", action="store_true")
    sp.set_defaults(func=cmd_show)

    sp = sub.add_parser("history", help="file history on each side since base")
    sp.add_argument("file")
    sp.add_argument("--side", choices=["ours", "theirs", "both"], default="both")
    sp.add_argument("--max-history", type=int, default=20)
    sp.set_defaults(func=cmd_history)

    sp = sub.add_parser("commit", help="show a commit's files (and optional diff)")
    sp.add_argument("sha")
    sp.add_argument("--diff", action="store_true")
    sp.add_argument("--file", default=None, help="limit diff to this path")
    sp.set_defaults(func=cmd_commit)

    sp = sub.add_parser("resolve", help="apply a resolution (proposal or --direct)")
    sp.add_argument("file")
    sp.add_argument("--from", dest="from_", default="-", metavar="PATH|-",
                    help="read resolved content from PATH, or '-' for stdin")
    sp.add_argument("--direct", action="store_true",
                    help="overwrite the working tree file and stage it")
    sp.add_argument("--force", action="store_true",
                    help="with --direct, bypass the clean-tree guardrail")
    sp.add_argument("--allow-markers", action="store_true",
                    help="permit leftover conflict markers (not recommended)")
    sp.set_defaults(func=cmd_resolve)

    sp = sub.add_parser("check", help="is the tree clean enough for --direct?")
    sp.set_defaults(func=cmd_check)

    sp = sub.add_parser("guide", help="print the conflict-resolution methodology")
    sp.set_defaults(func=cmd_guide)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except GitError as exc:
        return _die(str(exc))
    except BrokenPipeError:  # e.g. piping into `head`
        return 0


if __name__ == "__main__":
    sys.exit(main())
