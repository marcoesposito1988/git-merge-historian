"""End-to-end tests against real conflicted repositories."""

from __future__ import annotations

from pathlib import Path

from gmh import conflicts as C
from gmh import context as X
from gmh import history as H
from gmh.repo import detect
from gmh.resolve import (
    ResolveError,
    apply_resolution,
    working_tree_blockers,
)


def test_detect_merge(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    assert state.operation == "merge"
    assert state.ours_rev == "HEAD"
    assert state.theirs_rev
    assert state.merge_base
    assert "MERGE" in state.orientation or "merge" in state.orientation.lower()


def test_unmerged_and_stages(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    paths = C.unmerged_paths(state.root)
    assert "calc.py" in paths
    cf = C.load_conflicted_file(state.root, "calc.py")
    assert cf.has_markers
    assert cf.base_blob and "def total" in cf.base_blob
    assert cf.ours_blob and "if i is not None" in cf.ours_blob
    assert cf.theirs_blob and "summate" in cf.theirs_blob


def test_hunk_parsing(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    cf = C.load_conflicted_file(state.root, "calc.py")
    assert len(cf.hunks) == 1
    h = cf.hunks[0]
    assert any("is not None" in line for line in h.ours)
    assert any("summate" in line for line in h.theirs)
    assert h.start_line < h.end_line


def test_blame_maps_lines_to_commits(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    cf = C.load_conflicted_file(state.root, "calc.py")
    blame = H.blame_hunk(state, cf, cf.hunks[0])
    ours_subjects = " ".join(c.subject for c in blame["ours"])
    theirs_subjects = " ".join(c.subject for c in blame["theirs"])
    assert "None" in ours_subjects            # our change reason
    assert "summate" in theirs_subjects       # their change reason


def test_related_commits_surface_cochanged_file(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    cf = C.load_conflicted_file(state.root, "calc.py")
    related = H.related_commits(state, cf)
    cochanged = dict(H.rank_cochanged_files(related, "calc.py"))
    # The feature commit touched helpers.py alongside calc.py.
    assert "helpers.py" in cochanged


def test_markdown_and_json_render(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    cf = C.load_conflicted_file(state.root, "calc.py")
    fc = X.build_file_context(state, cf)
    md = X.render_markdown(state, [fc])
    assert "calc.py" in md and "Conflict hunks" in md
    js = X.render_json(state, [fc])
    assert '"operation": "merge"' in js


def test_rebase_orientation_is_swapped(rebase_conflict_repo: Path):
    state = detect(cwd=str(rebase_conflict_repo))
    assert state.operation == "rebase"
    assert "SWAPPED" in state.orientation or "swapped" in state.orientation.lower()


# --------------------------------------------------------------------------- #
# resolve
# --------------------------------------------------------------------------- #

def test_resolve_proposal_writes_sidecar(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    resolved = "def add(a, b):\n    return a + b\n\ndef summate(items):\n    return sum(i for i in items if i is not None)\n"
    res = apply_resolution(state, "calc.py", resolved, direct=False)
    assert res.mode == "proposal"
    assert res.written_to.endswith(".gmh-resolved")
    assert Path(res.written_to).read_text().count("<<<<<<<") == 0
    # still unmerged (proposal doesn't stage)
    assert "calc.py" in C.unmerged_paths(state.root)


def test_resolve_rejects_residual_markers(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    bad = "<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> feature\n"
    try:
        apply_resolution(state, "calc.py", bad, direct=False)
        assert False, "expected ResolveError"
    except ResolveError as exc:
        assert "marker" in str(exc).lower()


def test_resolve_direct_stages_and_clears_conflict(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    resolved = "def add(a, b):\n    return a + b\n\ndef summate(items):\n    return sum(i for i in items if i is not None)\n"
    res = apply_resolution(state, "calc.py", resolved, direct=True)
    assert res.mode == "direct" and res.staged
    assert "calc.py" not in C.unmerged_paths(state.root)


def test_direct_blocked_by_unclean_tree(merge_conflict_repo: Path):
    state = detect(cwd=str(merge_conflict_repo))
    # Dirty an unrelated tracked file.
    (Path(state.root) / "helpers.py").write_text("def clamp(x):\n    return -1\n")
    blockers = working_tree_blockers(state)
    assert "helpers.py" in blockers
    try:
        apply_resolution(state, "calc.py", "def add(a,b):\n    return a+b\n",
                         direct=True)
        assert False, "expected ResolveError"
    except ResolveError as exc:
        assert "not clean" in str(exc).lower()
    # force overrides
    res = apply_resolution(state, "calc.py", "def add(a,b):\n    return a+b\n",
                           direct=True, force=True)
    assert res.mode == "direct"
