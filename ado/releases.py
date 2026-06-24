from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json


def vsrm_org_url(org_url: str) -> str:
    """Translate a dev.azure.com org URL to its vsrm (Release Management) host."""
    if "dev.azure.com/" in org_url:
        return org_url.replace("https://dev.azure.com/", "https://vsrm.dev.azure.com/")
    if ".visualstudio.com" in org_url and not org_url.startswith("https://vsrm."):
        return org_url.replace("https://", "https://vsrm.", 1)
    return org_url


@tool
def list_release_definitions(max_items: int = 100) -> dict[str, Any]:
    """List classic release definitions in the current project."""
    org_url, project, _ = ado_base_parts()
    vsrm_url = vsrm_org_url(org_url)
    top = max(1, min(max_items, 200))
    url = f"{vsrm_url}/{project}/_apis/release/definitions?$top={top}&api-version=7.1-preview.4"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    items = [
        {
            "id": r.get("id"),
            "name": r.get("name"),
            "path": r.get("path"),
            "is_deleted": r.get("isDeleted"),
            "created_on": r.get("createdOn"),
        }
        for r in values
        if isinstance(r, dict)
    ]
    return {"count": len(items), "definitions": items}


@tool
def get_release_definition(definition_id: int) -> dict[str, Any]:
    """Get full details for a classic release definition, including stages/environments."""
    org_url, project, _ = ado_base_parts()
    vsrm_url = vsrm_org_url(org_url)
    url = f"{vsrm_url}/{project}/_apis/release/definitions/{definition_id}?api-version=7.1-preview.4"
    data = request_json("GET", url)
    environments = data.get("environments", []) if isinstance(data.get("environments"), list) else []
    return {
        "id": data.get("id"),
        "name": data.get("name"),
        "path": data.get("path"),
        "revision": data.get("revision"),
        "stages": [
            {"id": e.get("id"), "name": e.get("name"), "rank": e.get("rank")}
            for e in environments
            if isinstance(e, dict)
        ],
    }


@tool
def list_releases(definition_id: int | None = None, status: str | None = None, max_items: int = 100) -> dict[str, Any]:
    """List classic releases, optionally filtered by definition id and status."""
    org_url, project, _ = ado_base_parts()
    vsrm_url = vsrm_org_url(org_url)
    top = max(1, min(max_items, 200))

    params = [f"$top={top}"]
    if definition_id is not None:
        params.append(f"definitionId={definition_id}")
    if status:
        params.append(f"statusFilter={status}")

    url = f"{vsrm_url}/{project}/_apis/release/releases?{'&'.join(params)}&api-version=7.1-preview.8"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    items: list[dict[str, Any]] = []
    for release in values:
        if not isinstance(release, dict):
            continue
        items.append(
            {
                "id": release.get("id"),
                "name": release.get("name"),
                "status": release.get("status"),
                "created_on": release.get("createdOn"),
                "definition": (release.get("releaseDefinition") or {}).get("name") if isinstance(release.get("releaseDefinition"), dict) else None,
            }
        )

    return {
        "count": len(items),
        "definition_id": definition_id,
        "status": status,
        "releases": items,
    }


@tool
def get_release_details(release_id: int) -> dict[str, Any]:
    """Get details for a classic release."""
    org_url, project, _ = ado_base_parts()
    vsrm_url = vsrm_org_url(org_url)
    url = f"{vsrm_url}/{project}/_apis/release/releases/{release_id}?api-version=7.1-preview.8"
    return request_json("GET", url)


@tool
def create_release(definition_id: int, description: str | None = None) -> dict[str, Any]:
    """Create a classic release from a release definition."""
    org_url, project, _ = ado_base_parts()
    vsrm_url = vsrm_org_url(org_url)
    url = f"{vsrm_url}/{project}/_apis/release/releases?api-version=7.1-preview.8"
    payload: dict[str, Any] = {"definitionId": definition_id}
    if description:
        payload["description"] = description
    return request_json("POST", url, json_body=payload)


@tool
def update_release_environment(release_id: int, environment_id: int, status: str) -> dict[str, Any]:
    """Deploy or change a release stage status (e.g. status='inProgress' to start a deployment)."""
    org_url, project, _ = ado_base_parts()
    vsrm_url = vsrm_org_url(org_url)
    url = (
        f"{vsrm_url}/{project}/_apis/release/releases/{release_id}"
        f"/environments/{environment_id}?api-version=7.1-preview.7"
    )
    return request_json("PATCH", url, json_body={"status": status})


@tool
def list_release_approvals(assigned_to_filter: str = "pending", max_items: int = 100) -> dict[str, Any]:
    """List release approvals (pending by default) for the current project."""
    org_url, project, _ = ado_base_parts()
    vsrm_url = vsrm_org_url(org_url)
    top = max(1, min(max_items, 200))
    url = (
        f"{vsrm_url}/{project}/_apis/release/approvals"
        f"?statusFilter={assigned_to_filter}&$top={top}&api-version=7.1-preview.3"
    )
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": a.get("id"),
            "status": a.get("status"),
            "release": (a.get("release") or {}).get("name") if isinstance(a.get("release"), dict) else None,
            "environment": (a.get("releaseEnvironment") or {}).get("name") if isinstance(a.get("releaseEnvironment"), dict) else None,
            "approver": (a.get("approver") or {}).get("displayName") if isinstance(a.get("approver"), dict) else None,
        }
        for a in values
        if isinstance(a, dict)
    ]
    return {"count": len(items), "approvals": items}


@tool
def update_release_approval(approval_id: int, status: str, comment: str | None = None) -> dict[str, Any]:
    """Approve or reject a release approval (status='approved' or 'rejected')."""
    org_url, project, _ = ado_base_parts()
    vsrm_url = vsrm_org_url(org_url)
    url = f"{vsrm_url}/{project}/_apis/release/approvals/{approval_id}?api-version=7.1-preview.3"
    payload: dict[str, Any] = {"status": status}
    if comment:
        payload["comments"] = comment
    return request_json("PATCH", url, json_body=payload)
