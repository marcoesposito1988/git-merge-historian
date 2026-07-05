# Copilot instructions: git conflict resolution

Append this to your repository's `.github/copilot-instructions.md`.

---

## Resolving git conflicts

For any git merge, rebase, cherry-pick, or revert conflict, use the
`git-merge-historian` MCP tools (`list_conflicts`, `gather_context`,
`get_commit`, `apply_resolution`) — configured in `.vscode/mcp.json` — or the
`gmh` CLI in the terminal. Do not resolve from the two conflicting versions
alone; use the history.

1. `list_conflicts` — read the ours/theirs orientation (rebase **swaps** them:
   "theirs" is your own commit being replayed).
2. `gather_context <file>` — per hunk: base/ours/theirs, the commits behind each
   side's lines, per-side history, and co-changed files.
3. `get_commit <sha>` — inspect a commit and the sibling files it touched when a
   hunk is unclear.
4. Preserve both sides' intent; take-ours/theirs only when one supersedes the
   other. Never leave conflict markers.
5. Apply with `apply_resolution` (proposal sidecar by default; `direct=true`
   overwrites + stages, refusing on an unclean tree).
6. Verify no conflicts remain and build/test. Don't commit or `--continue`
   unless asked.
