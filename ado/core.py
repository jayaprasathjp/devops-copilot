from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json


@tool
def list_projects(max_items: int = 200) -> dict[str, Any]:
    """List all projects in the Azure DevOps organization."""
    org_url, _, api_version = ado_base_parts()
    top = max(1, min(max_items, 1000))
    url = f"{org_url}/_apis/projects?$top={top}&api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": p.get("id"),
            "name": p.get("name"),
            "description": p.get("description"),
            "state": p.get("state"),
            "visibility": p.get("visibility"),
        }
        for p in values
        if isinstance(p, dict)
    ]
    return {"count": len(items), "projects": items}


@tool
def get_project(project_name: str | None = None) -> dict[str, Any]:
    """Get details for a project (defaults to the configured project)."""
    org_url, project, api_version = ado_base_parts()
    target = project_name or project
    url = f"{org_url}/_apis/projects/{target}?api-version={api_version}"
    data = request_json("GET", url)
    return {
        "id": data.get("id"),
        "name": data.get("name"),
        "description": data.get("description"),
        "state": data.get("state"),
        "visibility": data.get("visibility"),
        "last_update_time": data.get("lastUpdateTime"),
    }


@tool
def list_project_processes() -> dict[str, Any]:
    """List the work item processes available in the organization (Agile, Scrum, CMMI, custom)."""
    org_url, _, _ = ado_base_parts()
    url = f"{org_url}/_apis/work/processes?api-version=7.1-preview.2"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "type_id": p.get("typeId"),
            "name": p.get("name"),
            "reference_name": p.get("referenceName"),
            "is_default": p.get("isDefault"),
            "is_enabled": p.get("isEnabled"),
        }
        for p in values
        if isinstance(p, dict)
    ]
    return {"count": len(items), "processes": items}
