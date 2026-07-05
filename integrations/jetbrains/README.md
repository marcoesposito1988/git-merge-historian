# JetBrains AI Assistant (IntelliJ IDEA, CLion, PyCharm, …)

Two pieces: the **tools** (MCP server) and the **methodology** (a prompt/rule so
the agent uses them well).

## 1. Register the MCP server

Settings → **Tools → AI Assistant → Model Context Protocol (MCP)** → **Add**.
Import `../mcp-config/jetbrains.mcp.json`, or set:

- **Command:** `uvx`
- **Arguments:** `--from` `git-merge-historian[mcp]` `gmh-mcp`

After it connects you should see tools: `list_conflicts`, `gather_context`,
`get_file_history`, `get_commit`, `apply_resolution_tool`, and the
`resolve_conflicts` prompt.

If `uvx` isn't on the IDE's PATH, install once with
`pipx install "git-merge-historian[mcp]"` and use the `gmh-mcp` command (or its
absolute path).

## 2. Give the agent the methodology

JetBrains AI Assistant reads project guidelines. Add the conflict methodology so
the agent knows to reach for these tools: copy
[`../AGENTS.md`](../AGENTS.md) content into your project guidelines (Settings →
AI Assistant → **Project rules / guidelines**), or simply tell the agent in
chat: *"Resolve this conflict using the git-merge-historian tools; follow the
resolve_conflicts prompt."*

## 3. Use it

With a merge/rebase stopped on a conflict, ask the assistant:

> Solve the current merge conflict. Use git-merge-historian: check the
> orientation, gather context for each conflicted file, read the history behind
> each side, and propose a resolution that preserves both intents.

The agent will call `gather_context`, reason over the history, and either edit
the files (review the diff) or call `apply_resolution_tool`.
