# Resolving git conflicts (AGENTS.md snippet)

Copy this into your project's `AGENTS.md` (or append to an existing one). It
works with any agent that reads `AGENTS.md` and can run shell commands.

---

## Git merge/rebase conflicts

When asked to resolve a git merge, rebase, cherry-pick, or revert conflict, use
the `git-merge-historian` CLI (`gmh`) — do not resolve from the two conflicting
versions alone.

1. `gmh conflicts` — list conflicts and read the ours/theirs orientation.
   Remember rebase **swaps** the sides ("theirs" is your own commit).
2. `gmh context <file>` — for each hunk: base/ours/theirs, the commits that
   introduced each side's lines, per-side history, and co-changed files.
3. `gmh commit <sha> --diff` — inspect a specific commit and the sibling files
   it touched when a hunk's intent is unclear.
4. Compose a resolution that preserves both sides' *intent*; take-ours/theirs
   only when one side supersedes the other. Never leave conflict markers.
5. Apply with your editor, or `gmh resolve <file> --from resolved.txt`
   (add `--direct` to overwrite + stage; refuses on an unclean tree).
6. `gmh conflicts` should be empty; build/test. Don't `git commit` /
   `--continue` unless asked.

Run `gmh guide` for the full methodology.
