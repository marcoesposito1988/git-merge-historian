"""Access to the canonical conflict-resolution methodology text.

The text lives in ``data/METHODOLOGY.md`` so the MCP prompt, the CLI ``guide``
command, and the packaged Skill all serve the exact same words.
"""

from __future__ import annotations


def methodology() -> str:
    try:
        from importlib.resources import files
        return files("gmh").joinpath("data/METHODOLOGY.md").read_text(encoding="utf-8")
    except Exception:  # pragma: no cover - fallback for exotic layouts
        import os
        here = os.path.dirname(__file__)
        with open(os.path.join(here, "data", "METHODOLOGY.md"), encoding="utf-8") as fh:
            return fh.read()
