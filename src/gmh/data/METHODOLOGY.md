## Resolving a git conflict with history

You are resolving an in-progress git conflict (merge, rebase, cherry-pick, or
revert). Do **not** guess from the two conflicting versions alone. Use the
`git-merge-historian` tools (`gmh`) to understand *why* each side is the way it
is before you write a resolution.

### Workflow

1. **Orient yourself.** Run `gmh conflicts` (or the `list_conflicts` tool).
   Read the operation type and the ours/theirs orientation carefully.
   - In a **rebase**, the sides are swapped: "theirs" is *your own* commit being
     replayed, "ours" is the branch you are landing on. Keeping "theirs" keeps
     your work.

2. **Gather context per file.** Run `gmh context <file>` (or the
   `gather_context` tool). For each conflict hunk this gives you:
   - the base / ours / theirs versions of the hunk;
   - the commits that introduced the ours-lines and the theirs-lines;
   - the file's history on each side since the merge base;
   - other files that co-changed in those commits.

3. **Read the story, not just the diff.** For each hunk ask:
   - What was each side *trying to do*? Read the commit subjects behind each
     side's lines. A rename, a signature change, a bug fix, a revert?
   - Are the two changes **orthogonal** (both should survive) or **rival** (they
     touch the same intent and you must pick or combine)?
   - Did one side already incorporate the other's change earlier (look at the
     history), making one side redundant?

4. **Pull the thread when needed.** If a hunk is unclear, inspect the specific
   commit with `gmh commit <sha> --diff` (or `get_commit`). If the change
   depends on another file (e.g. a moved function, a renamed symbol, a changed
   interface), open the co-changed files it lists. A conflict is often only
   resolvable correctly by looking at a *sibling* file the same commit touched.

5. **Decide and compose.** Prefer a resolution that preserves the *intent* of
   both sides. Take-ours / take-theirs is correct only when one side's intent
   fully supersedes the other. When combining, make sure the result compiles
   logically: consistent names, no duplicated definitions, no half-applied
   refactor.

6. **Apply.**
   - Default (safe): write the resolved file and let the user review — either
     via your own editor tools, or `gmh resolve <file> --from resolved.txt`
     which writes a `<file>.gmh-resolved` sidecar to diff against.
   - Direct: `gmh resolve <file> --from resolved.txt --direct` overwrites the
     working-tree file and stages it. It refuses if the working tree has
     unrelated unstaged changes (pass `--force` only if you understand why).
   - Never leave conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`) in the
     result. The tools reject them unless explicitly overridden.

7. **Verify.** After resolving all files, confirm none remain
   (`gmh conflicts`), then build/test before continuing the merge or rebase.
   Do **not** run `git commit`, `git rebase --continue`, or `git merge
   --continue` unless the user asked you to.

### Judgment rules

- When the history shows one side is a **strict superset** (it already contains
  the other side's change plus more), keep the superset.
- When both sides changed **different lines for different reasons**, keep both.
- When both sides changed the **same logical thing differently**, this is a real
  semantic conflict: explain the trade-off to the user and pick the option that
  matches the newer/authoritative intent, or ask if it is genuinely ambiguous.
- If resolving correctly requires information the tools don't surface (external
  API behavior, product intent), say so rather than guessing.
