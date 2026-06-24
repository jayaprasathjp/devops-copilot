from __future__ import annotations

import base64
import os
import re
import subprocess
from typing import Any

import requests


class ADOAPIError(RuntimeError):
    pass


def required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ADOAPIError(f"Missing required environment variable: {name}")
    return value


def optional_env(name: str) -> str | None:
    value = os.getenv(name)
    return value if value else None


def ado_base_parts() -> tuple[str, str, str]:
    org_url = required_env("ADO_ORG_URL").rstrip("/")
    project = required_env("ADO_PROJECT")
    api_version = os.getenv("ADO_API_VERSION", "7.1")
    return org_url, project, api_version


def auth_headers(content_type: str = "application/json") -> dict[str, str]:
    pat = required_env("ADO_PAT")
    token = base64.b64encode(f":{pat}".encode("utf-8")).decode("utf-8")
    return {
        "Authorization": f"Basic {token}",
        "Content-Type": content_type,
    }


def request_json(method: str, url: str, *, json_body: Any | None = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
    merged_headers = headers or auth_headers()
    response = requests.request(
        method=method,
        url=url,
        headers=merged_headers,
        json=json_body,
        timeout=30,
    )

    if not response.ok:
        detail = response.text[:1000]
        raise ADOAPIError(f"ADO request failed ({response.status_code}) for {url}: {detail}")

    if not response.text:
        return {}

    try:
        return response.json()
    except ValueError as exc:
        raise ADOAPIError(f"Failed to parse JSON response from {url}") from exc


def run_git_command(args: list[str]) -> str:
    try:
        completed = subprocess.run(
            ["git", *args],
            check=True,
            text=True,
            capture_output=True,
        )
        return completed.stdout.strip()
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.strip() if exc.stderr else str(exc)
        raise RuntimeError(f"Git command failed: git {' '.join(args)}\n{stderr}") from exc


def flatten_iteration_paths(node: dict[str, Any], out: list[str]) -> None:
    path = node.get("path")
    if isinstance(path, str) and path:
        out.append(path)

    children = node.get("children", [])
    if not isinstance(children, list):
        return

    for child in children:
        if isinstance(child, dict):
            flatten_iteration_paths(child, out)


def resolve_iteration_paths(iteration_token: str) -> list[str]:
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wit/classificationnodes/Iterations?$depth=10&api-version={api_version}"
    tree = request_json("GET", url)

    all_paths: list[str] = []
    flatten_iteration_paths(tree, all_paths)

    token = iteration_token.lower().strip()
    return [path for path in all_paths if token in path.lower()]


def build_assignee_wiql_clauses(assigned_to_user: str) -> list[str]:
    """Return one CONTAINS clause per significant name token for fuzzy person matching.

    ADO stores identity as "First Last <email>" or "First Last (Org)" so a single
    full-name CONTAINS can miss. Splitting into tokens and ANDing each means
    "praveen" or "praveen balaji" or "balaji" all reliably match the same person.
    """
    tokens = [
        t.strip().replace("'", "''")
        for t in re.split(r"\s+", assigned_to_user.strip())
        if len(t.strip()) >= 2
    ]
    if not tokens:
        safe = assigned_to_user.strip().replace("'", "''")
        return [f"[System.AssignedTo] CONTAINS '{safe}'"]
    return [f"[System.AssignedTo] CONTAINS '{token}'" for token in tokens]


def build_iteration_wiql_clause(iteration: str | None) -> tuple[str | None, list[str]]:
    if not iteration:
        return None, []

    matched_iteration_paths = resolve_iteration_paths(iteration)
    if not matched_iteration_paths:
        raise ADOAPIError(f"No iteration path matched '{iteration}' in project '{required_env('ADO_PROJECT')}'.")

    def normalise_iteration_path(raw: str) -> str:
        p = raw.lstrip("\\")
        parts = p.split("\\", 2)  # ["ProjectName", "Iteration", "rest"]
        if len(parts) == 3 and parts[1].lower() == "iteration":
            p = parts[0] + "\\" + parts[2]
        elif len(parts) == 2 and parts[1].lower() == "iteration":
            p = parts[0]
        return p

    selected_paths = [normalise_iteration_path(p) for p in matched_iteration_paths[:10]]
    clauses = [f"[System.IterationPath] UNDER '{path.replace(chr(39), chr(39) + chr(39))}'" for path in selected_paths]
    return "(" + " OR ".join(clauses) + ")", matched_iteration_paths


def infer_repo_name_from_origin() -> str | None:
    try:
        origin_url = run_git_command(["config", "--get", "remote.origin.url"])
    except Exception:
        return None

    https_match = re.search(r"/_git/([^/]+?)(?:\.git)?$", origin_url)
    if https_match:
        return https_match.group(1)

    ssh_match = re.search(r"/v3/[^/]+/[^/]+/([^/]+?)(?:\.git)?$", origin_url)
    if ssh_match:
        return ssh_match.group(1)

    return None


def resolve_repo_id() -> str:
    explicit_repo_id = optional_env("ADO_REPO_ID")
    if explicit_repo_id:
        return explicit_repo_id

    org_url, project, api_version = ado_base_parts()
    repo_name = optional_env("ADO_REPO_NAME") or infer_repo_name_from_origin()
    if not repo_name:
        raise ADOAPIError(
            "Repository could not be resolved. Set ADO_REPO_NAME or ADO_REPO_ID, "
            "or ensure git remote.origin.url points to an Azure DevOps repo."
        )

    url = f"{org_url}/{project}/_apis/git/repositories?api-version={api_version}"
    repos = request_json("GET", url)
    values = repos.get("value", [])

    for repo in values:
        if str(repo.get("name", "")).lower() == repo_name.lower():
            repo_id = repo.get("id")
            if repo_id:
                return str(repo_id)

    raise ADOAPIError(f"Repository '{repo_name}' not found in project '{project}'.")
