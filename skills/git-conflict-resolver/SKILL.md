---
name: git-conflict-resolver
description: Resolve an in-progress git merge, rebase, cherry-pick, or revert conflict using file history and line-level blame, not just the two conflicting versions. Use when the user asks to solve/fix a merge or rebase conflict, when a merge/rebase/cherry-pick has stopped with conflicts, or when the working tree contains conflict markers (<<<<<<< ======= >>>>>>>).
---

# git-conflict-resolver

Resolve git conflicts by understanding *why* each side changed, using
`git-merge-historian` (`gmh`). This skill assumes `gmh` is available either as a
CLI (`gmh ...`) or as MCP tools (`list_conflicts`, `gather_context`,
`get_file_history`, `get_commit`, `apply_resolution`). If neither is present,
tell the user to install it (see the project README) and stop.

## Tools

CLI (each has an MCP equivalent in parentheses):

- `gmh conflicts` — list conflicted files + ours/theirs orientation (`list_conflicts`)
- `gmh context <file>` — the primary command: hunks with base/ours/theirs,
  the commits behind each side's lines, per-side history, and co-changed files
  (`gather_context`)
- `gmh history <file> --side both` — file history per side (`get_file_history`)
- `gmh commit <sha> --diff` — a commit's files and diff (`get_commit`)
- `gmh resolve <file> --from <resolved>` — write a review sidecar;
  add `--direct` to overwrite + stage the working-tree file (`apply_resolution`)

Run `gmh guide` to print this methodology at any time.

## Methodology

<!-- Mirrors src/gmh/data/METHODOLOGY.md (the canonical copy served by the MCP
     `resolve_conflicts` prompt and `gmh guide`). Keep the two in sync. -->

You are resolving an in-progress git conflict. Do **not** guess from the two
conflicting versions alone. Understand *why* each side is the way it is first.

1. **Orient.** `gmh conflicts`. Note the operation and the ours/theirs meaning.
   In a **rebase** the sides are swapped: "theirs" is *your* commit being
   replayed; keeping "theirs" keeps your work.

2. **Gather context per file.** `gmh context <file>`. For each hunk you get the
   base/ours/theirs text, the commits that introduced each side's lines, the
   file's history on each side since the merge base, and other files that
   co-changed in those commits.

3. **Read the story.** For each hunk: what was each side trying to do (read the
   commit subjects behind its lines)? Are the changes **orthogonal** (keep both)
   or **rival** (pick/combine)? Did one side already absorb the other earlier?

4. **Pull the thread.** If unclear, `gmh commit <sha> --diff`. If a change
   depends on another file (moved function, renamed symbol, changed interface),
   open the co-changed files it lists — conflicts are often only resolvable
   correctly by reading a sibling file the same commit touched.

5. **Decide and compose.** Preserve the *intent* of both sides. Take-ours /
   take-theirs is right only when one side fully supersedes the other. When
   combining, keep the result internally consistent (names, no duplicated
   defs, no half-applied refactor).

6. **Apply.** Default safe path: write the file and let the user review (your
   editor tools, or `gmh resolve <file> --from resolved.txt` for a
   `.gmh-resolved` sidecar). Direct path: add `--direct` to overwrite + stage;
   it refuses on an unclean tree unless `--force`. Never leave conflict markers.

7. **Verify.** `gmh conflicts` should be empty; build/test. Do **not** run
   `git commit` / `--continue` unless the user asked.

### Judgment rules

- One side is a strict **superset** → keep the superset.
- Both changed **different lines for different reasons** → keep both.
- Both changed the **same logical thing differently** → real semantic conflict:
  explain the trade-off, pick the authoritative/newer intent, or ask if truly
  ambiguous.
- If correct resolution needs info the tools don't surface (external API/product
  intent), say so rather than guessing.
