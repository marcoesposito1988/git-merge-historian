# MCP server setup

`gmh-mcp` is a stdio MCP server. The launch command is the same everywhere; only
the config file and its wrapping key differ per client.

**Recommended command (no install, needs [uv](https://docs.astral.sh/uv/)):**

```
uvx --from "git-merge-historian[mcp]" gmh-mcp
```

**Or, if you installed it** (`pipx install "git-merge-historian[mcp]"`): just
`gmh-mcp`.

The server uses the client's working directory as the repo, so open your project
folder in the IDE. You can also pass an explicit `repo` argument to any tool.

Snippets below are also provided as ready-to-copy files in this folder.

---

## Claude Code / Claude Desktop

Project-scoped `.mcp.json` (Claude Code) or `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "git-merge-historian": {
      "command": "uvx",
      "args": ["--from", "git-merge-historian[mcp]", "gmh-mcp"]
    }
  }
}
```

Or one-liner: `claude mcp add git-merge-historian -- uvx --from "git-merge-historian[mcp]" gmh-mcp`

## Cursor

`.cursor/mcp.json` (project) or `~/.cursor/mcp.json` (global) — same
`mcpServers` shape as above. See `cursor.mcp.json`.

## VS Code (GitHub Copilot / Agent mode)

`.vscode/mcp.json` — note VS Code wraps servers under `"servers"`, not
`"mcpServers"`. See `vscode.mcp.json`:

```json
{
  "servers": {
    "git-merge-historian": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "git-merge-historian[mcp]", "gmh-mcp"]
    }
  }
}
```

## JetBrains AI Assistant (IntelliJ, CLion, PyCharm, …)

Settings → **Tools → AI Assistant → Model Context Protocol (MCP)** → **Add**.
Either import a JSON config (same `mcpServers` shape as Claude — see
`jetbrains.mcp.json`) or fill the fields manually:

- **Command:** `uvx`
- **Arguments:** `--from` `git-merge-historian[mcp]` `gmh-mcp`

(Menu wording varies slightly across JetBrains releases; recent 2024.3+ builds
support MCP. If `uvx` isn't found, use the absolute path or the installed
`gmh-mcp` binary.)

## Windsurf / other MCP clients

Use `mcp_config.json` with the `mcpServers` shape from the Claude snippet.
