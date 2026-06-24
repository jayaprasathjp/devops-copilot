from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json, resolve_repo_id


@tool
def create_pull_request(
    title: str,
    description: str,
    source_branch: str,
    target_branch: str = "dev",
    work_item_id: int | None = None,
) -> dict[str, Any]:
    """Create an Azure DevOps pull request and optionally link a work item."""
    org_url, project, api_version = ado_base_parts()
    repo_id = resolve_repo_id()
    url = f"{org_url}/{project}/_apis/git/repositories/{repo_id}/pullrequests?api-version={api_version}"

    source_ref = source_branch if source_branch.startswith("refs/heads/") else f"refs/heads/{source_branch}"
    target_ref = target_branch if target_branch.startswith("refs/heads/") else f"refs/heads/{target_branch}"

    payload: dict[str, Any] = {
        "title": title,
        "description": description,
        "sourceRefName": source_ref,
        "targetRefName": target_ref,
    }

    if work_item_id is not None:
        payload["workItemRefs"] = [{"id": str(work_item_id)}]

    return request_json("POST", url, json_body=payload)
