"""Low-level Azure DevOps client: configuration, auth, HTTP, and WIQL helpers."""

from core.ado_client import (
    ADOAPIError,
    ado_base_parts,
    auth_headers,
    build_assignee_wiql_clauses,
    build_iteration_wiql_clause,
    optional_env,
    request_json,
    required_env,
    resolve_repo_id,
    run_git_command,
)

__all__ = [
    "ADOAPIError",
    "ado_base_parts",
    "auth_headers",
    "build_assignee_wiql_clauses",
    "build_iteration_wiql_clause",
    "optional_env",
    "request_json",
    "required_env",
    "resolve_repo_id",
    "run_git_command",
]
