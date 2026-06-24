"""Flat tool facade for the graph layer.

Re-exports every Azure DevOps ``@tool`` from :mod:`ado` so graph nodes
can import tools from a single stable module, plus a small output summarizer.
"""

from __future__ import annotations

import json
from typing import Any

from ado import *  # noqa: F401,F403  (re-export all tools)
from ado import ALL_TOOLS
from ado import __all__ as _ado_all


def summarize_tool_output(value: dict[str, Any]) -> str:
    """Return a compact, length-bounded JSON rendering of a tool result."""
    try:
        return json.dumps(value, indent=2)[:4000]
    except TypeError:
        return str(value)


__all__ = [*_ado_all, "ALL_TOOLS", "summarize_tool_output"]
