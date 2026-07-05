# git-merge-historian

**History-aware git conflict resolution for AI agents.**

When an AI agent resolves a merge or rebase conflict, it usually sees only the
two conflicting versions — and guesses. `git-merge-historian` gives the agent
the missing context: for every conflict hunk it surfaces the commits that
introduced each side's lines, each file's history since the merge base, and the
*other files those commits touched*. The agent can then resolve based on what
each side was actually trying to do.

It ships as one stdlib-only Python package with two faces:

- a **CLI** (`gmh`) — usable by any agent with a terminal, and by humans;
- an **MCP server** (`gmh-mcp`) — works in JetBrains AI Assistant, Cursor,
  VS Code / Copilot, Claude, Windsurf, and other MCP clients.

Plus a portable **methodology** shipped as an Anthropic Skill, an MCP prompt,
and drop-in rules files for each IDE.

---

## What it does

Given an in-progress `merge`, `rebase`, `cherry-pick`, or `revert` conflict:

- **Orients** the agent — including the rebase gotcha where "ours" and "theirs"
  are swapped.
- **Extracts each hunk's** base / ours / theirs from the index (stages 1/2/3),
  even for diff3-style markers.
- **Blames the conflicting lines** on each side back to the commits that wrote
  them — so the agent reads *why*, not just *what*.
- **Lists per-side file history** since the merge base.
- **Ranks co-changed files** — the siblings a change depended on, which are
  often required to resolve correctly.
- **Applies** a resolution safely: a review sidecar by default, or `--direct`
  to overwrite + stage, refusing when the working tree has unrelated unstaged
  edits.

## Install

Requires Python 3.9+ and `git`. The core CLI has no dependencies; the MCP
server needs the `mcp` package (the `[mcp]` extra).

```bash
# Run without installing (recommended), via uv:
uvx git-merge-historian --help                       # CLI
uvx --from "git-merge-historian[mcp]" gmh-mcp        # MCP server

# Or install:
pipx install "git-merge-historian[mcp]"              # gmh + gmh-mcp on PATH
```

> Until it's published to PyPI, install from source: `pipx install
> "git-merge-historian[mcp] @ git+https://github.com/marcoesposito1988/git-merge-historian"`
> or clone and `pip install -e ".[mcp]"`.

## CLI usage

```bash
gmh conflicts                 # list conflicts + ours/theirs orientation
gmh context <file>            # THE command: hunks + blame + history + siblings
gmh context                   # ...for every conflicted file
gmh context <file> --diffs    # also inline the related commits' diffs
gmh history <file>            # per-side history since the merge base
gmh commit <sha> --diff       # a commit's files + diff (inspect a side's intent)
gmh resolve <file> --from resolved.txt          # write <file>.gmh-resolved to review
gmh resolve <file> --from resolved.txt --direct # overwrite + stage (needs clean tree)
gmh check                     # would --direct be blocked by an unclean tree?
gmh guide                     # print the resolution methodology
```

Use `-C/--repo PATH` to point at another repo. `gmh context --format json` emits
a structured bundle.

<details>
<summary>Example <code>gmh context</code> output</summary>

```
#### Hunk 1 (working lines 4-10)
_Ours:_      def total(items): return sum(i for i in items if i is not None)
_Theirs:_    def summate(items): return sum(items)

_Ours lines introduced by:_   082934c main: total() skips None values
_Theirs lines introduced by:_ 7f0d840 feature: rename total->summate; clamp floors at 0

### Files that co-changed with this one
- helpers.py (in 2 related commits)
```

The agent now knows: main fixed a `None` bug; the feature renamed the function
*and* touched `helpers.py`. The correct merge keeps the rename **and** the
`None` fix — and prompts a look at `helpers.py`.
</details>

## Use it inside an AI agent / IDE

The tools are only as good as the agent knowing to use them. Set up **both** the
server and the methodology:

| Environment | MCP config | Methodology |
|---|---|---|
| **JetBrains AI Assistant** (CLion, IntelliJ, PyCharm) | [`integrations/jetbrains/`](integrations/jetbrains/README.md) | project rules ← `integrations/AGENTS.md` |
| **Cursor** | [`integrations/mcp-config/cursor.mcp.json`](integrations/mcp-config/cursor.mcp.json) → `.cursor/mcp.json` | [`integrations/cursor/`](integrations/cursor/.cursor/rules/git-conflict-resolver.mdc) |
| **VS Code / Copilot** | [`integrations/mcp-config/vscode.mcp.json`](integrations/mcp-config/vscode.mcp.json) → `.vscode/mcp.json` | [`integrations/vscode/`](integrations/vscode/.github/copilot-instructions.md) |
| **Claude Code / Desktop** | [`integrations/mcp-config/claude.mcp.json`](integrations/mcp-config/claude.mcp.json) | [`skills/git-conflict-resolver/`](skills/git-conflict-resolver/SKILL.md) |
| **Any agent with a shell** | — (call the `gmh` CLI) | [`integrations/AGENTS.md`](integrations/AGENTS.md) |

See [`integrations/mcp-config/README.md`](integrations/mcp-config/README.md) for
the exact per-client details. Then just ask:

> Solve the current merge conflict with git-merge-historian — check the
> orientation, gather context per file, and preserve both sides' intent.

### MCP tools exposed

`list_conflicts`, `gather_context`, `get_file_history`, `get_commit`,
`apply_resolution_tool`, and the `resolve_conflicts` prompt (the full
methodology).

## How resolutions are applied (safety)

- **Proposal (default):** writes `<file>.gmh-resolved`; nothing staged. Diff and
  adopt it yourself.
- **Direct (`--direct` / `direct=true`):** overwrites the working-tree file and
  `git add`s it. It **refuses** if any *tracked* file has unstaged changes and
  isn't itself conflicted (the normal mid-merge state — unmerged files, staged
  auto-merges, untracked files — is fine). Override with `--force`.
- Conflict markers left in the result are rejected unless explicitly allowed.
- It never runs `git commit`, `git merge --continue`, or `git rebase
  --continue`. That stays with you (or an explicit request).

## Development

```bash
pip install -e ".[mcp]"
python -m pytest            # tests build real merge/rebase conflict repos
```

Layout: `src/gmh/` (engine, CLI, MCP server) · `skills/` · `integrations/` ·
`tests/`. The methodology has one canonical source,
`src/gmh/data/METHODOLOGY.md`, served by `gmh guide` and the MCP prompt.

## License

MIT — see [LICENSE](LICENSE).
