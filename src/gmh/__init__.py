"""git-merge-historian (gmh).

Gives AI agents the context needed to resolve git merge/rebase/cherry-pick
conflicts: the three conflict sides (base/ours/theirs), each file's history
since the merge base, line-level blame mapping conflicting lines to the commits
that introduced them, and the *other* files those commits touched.

The core is stdlib-only and shells out to `git`. It is exposed both as a CLI
(`gmh`) and as an MCP server (`gmh-mcp`).
"""

__version__ = "0.1.0"
