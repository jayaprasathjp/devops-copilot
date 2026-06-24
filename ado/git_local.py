from __future__ import annotations

from langchain_core.tools import tool

from core.ado_client import run_git_command


@tool
def git_current_branch() -> str:
    """Return the current git branch name."""
    return run_git_command(["rev-parse", "--abbrev-ref", "HEAD"])


@tool
def git_diff_dev_head() -> str:
    """Return git diff for dev...HEAD."""
    return run_git_command(["diff", "dev...HEAD"])
