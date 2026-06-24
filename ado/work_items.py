from __future__ import annotations

from typing import Any
from urllib.parse import quote

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, auth_headers, build_assignee_wiql_clauses, build_iteration_wiql_clause, request_json


FRIENDLY_FIELD_MAP: dict[str, str] = {
    "title": "System.Title",
    "state": "System.State",
    "description": "System.Description",
    "assignedto": "System.AssignedTo",
    "assigned_to": "System.AssignedTo",
    "assigned": "System.AssignedTo",
    "iteration": "System.IterationPath",
    "iterationpath": "System.IterationPath",
    "area": "System.AreaPath",
    "areapath": "System.AreaPath",
    "tags": "System.Tags",
    "priority": "Microsoft.VSTS.Common.Priority",
    "severity": "Microsoft.VSTS.Common.Severity",
    "storypoints": "Microsoft.VSTS.Scheduling.StoryPoints",
    "story_points": "Microsoft.VSTS.Scheduling.StoryPoints",
}


def _flatten_node_paths(node: dict[str, Any], out: list[dict[str, str]]) -> None:
    name = str(node.get("name", "")).strip()
    path = str(node.get("path", "")).strip()
    if name and path:
        out.append({"name": name, "path": path})

    children = node.get("children", [])
    if not isinstance(children, list):
        return

    for child in children:
        if isinstance(child, dict):
            _flatten_node_paths(child, out)


def _map_field_name(name: str) -> str:
    key = name.strip().replace(" ", "").replace("-", "").lower()
    return FRIENDLY_FIELD_MAP.get(key, name)


def _work_item_reference_url(org_url: str, project: str, work_item_id: int, api_version: str) -> str:
    return f"{org_url}/{project}/_apis/wit/workitems/{work_item_id}?api-version={api_version}"


@tool
def list_iterations(depth: int = 10) -> dict[str, Any]:
    """List iteration paths (sprints) for the current project."""
    org_url, project, api_version = ado_base_parts()
    capped_depth = max(1, min(depth, 10))
    url = f"{org_url}/{project}/_apis/wit/classificationnodes/Iterations?$depth={capped_depth}&api-version={api_version}"
    tree = request_json("GET", url)

    paths: list[dict[str, str]] = []
    _flatten_node_paths(tree, paths)
    return {
        "count": len(paths),
        "depth": capped_depth,
        "iterations": paths,
    }


@tool
def list_area_paths(depth: int = 10) -> dict[str, Any]:
    """List area paths for the current project."""
    org_url, project, api_version = ado_base_parts()
    capped_depth = max(1, min(depth, 10))
    url = f"{org_url}/{project}/_apis/wit/classificationnodes/Areas?$depth={capped_depth}&api-version={api_version}"
    tree = request_json("GET", url)

    paths: list[dict[str, str]] = []
    _flatten_node_paths(tree, paths)
    return {
        "count": len(paths),
        "depth": capped_depth,
        "areas": paths,
    }


@tool
def list_project_teams() -> dict[str, Any]:
    """List teams in the current ADO project."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/_apis/projects/{project}/teams?api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    teams = [{"id": v.get("id"), "name": v.get("name")} for v in values]
    return {"count": len(teams), "teams": teams}


@tool
def list_work_item_types() -> dict[str, Any]:
    """List available work item types in the current project process."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wit/workitemtypes?api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    types = [
        {
            "name": v.get("name"),
            "reference_name": v.get("referenceName"),
            "description": v.get("description"),
            "color": v.get("color"),
        }
        for v in values
    ]
    return {"count": len(types), "types": types}


@tool
def get_work_item_detail(id: int, expand_relations: bool = True) -> dict[str, Any]:
    """Get detailed information for a work item by ID."""
    org_url, project, api_version = ado_base_parts()
    expand_token = "all" if expand_relations else "fields"
    url = f"{org_url}/{project}/_apis/wit/workitems/{id}?$expand={expand_token}&api-version={api_version}"
    data = request_json("GET", url)

    fields = data.get("fields", {}) if isinstance(data.get("fields"), dict) else {}
    relations = data.get("relations", []) if isinstance(data.get("relations"), list) else []
    return {
        "id": data.get("id", id),
        "rev": data.get("rev"),
        "url": data.get("url"),
        "fields": fields,
        "relations": relations,
        "relation_count": len(relations),
    }


@tool
def search_work_items(
    text: str | None = None,
    work_item_type: str | None = None,
    state: str | None = None,
    iteration: str | None = None,
    assigned_to_me: bool = False,
    assigned_to_user: str | None = None,
    include_closed: bool = True,
    max_items: int = 200,
) -> dict[str, Any]:
    """Search work items with common PM filters. Use assigned_to_user for fuzzy person search."""
    org_url, project, api_version = ado_base_parts()
    wiql_url = f"{org_url}/{project}/_apis/wit/wiql?api-version={api_version}"

    where_parts: list[str] = ["[System.Id] > 0"]
    if work_item_type:
        safe_type = work_item_type.replace("'", "''")
        where_parts.append(f"[System.WorkItemType] = '{safe_type}'")
    if state:
        safe_state = state.replace("'", "''")
        where_parts.append(f"[System.State] = '{safe_state}'")
    if assigned_to_user:
        where_parts.extend(build_assignee_wiql_clauses(assigned_to_user))
    elif assigned_to_me:
        where_parts.append("[System.AssignedTo] = @Me")
    if not include_closed:
        where_parts.append("[System.State] <> 'Closed'")

    matched_iteration_paths: list[str] = []
    iteration_clause, matched_iteration_paths = build_iteration_wiql_clause(iteration)
    if iteration_clause:
        where_parts.append(iteration_clause)

    if text:
        safe_text = text.replace("'", "''")
        where_parts.append(f"[System.Title] CONTAINS '{safe_text}'")

    where_clause = " AND ".join(where_parts)
    wiql = {
        "query": (
            "SELECT [System.Id], [System.Title], [System.State] "
            "FROM WorkItems "
            f"WHERE {where_clause} "
            "ORDER BY [System.ChangedDate] DESC"
        )
    }

    capped = max(1, min(max_items, 1000))
    query_result = request_json("POST", f"{wiql_url}&$top={capped}", json_body=wiql)
    wiql_items = query_result.get("workItems", []) if isinstance(query_result.get("workItems"), list) else []
    ids = [item.get("id") for item in wiql_items if item.get("id") is not None]

    if not ids:
        return {
            "count": 0,
            "work_items": [],
            "filters": {
                "text": text,
                "work_item_type": work_item_type,
                "state": state,
                "iteration": iteration,
                "assigned_to_me": assigned_to_me,
                "include_closed": include_closed,
            },
            "matched_iteration_paths": matched_iteration_paths,
            "capped_at": capped,
        }

    batch_url = f"{org_url}/{project}/_apis/wit/workitemsbatch?api-version={api_version}"
    batch = request_json(
        "POST",
        batch_url,
        json_body={
            "ids": ids,
            "fields": [
                "System.Id",
                "System.Title",
                "System.State",
                "System.WorkItemType",
                "System.AssignedTo",
                "System.IterationPath",
                "System.AreaPath",
                "System.Tags",
                "Microsoft.VSTS.Scheduling.StoryPoints",
            ],
        },
    )

    rows: list[dict[str, Any]] = []
    for item in batch.get("value", []):
        if not isinstance(item, dict):
            continue
        fields = item.get("fields", {}) if isinstance(item.get("fields"), dict) else {}
        assigned = fields.get("System.AssignedTo")
        assigned_display = assigned.get("displayName") if isinstance(assigned, dict) else assigned
        rows.append(
            {
                "id": fields.get("System.Id", item.get("id")),
                "title": fields.get("System.Title"),
                "state": fields.get("System.State"),
                "work_item_type": fields.get("System.WorkItemType"),
                "assigned_to": assigned_display,
                "iteration_path": fields.get("System.IterationPath"),
                "area_path": fields.get("System.AreaPath"),
                "tags": fields.get("System.Tags"),
                "story_points": fields.get("Microsoft.VSTS.Scheduling.StoryPoints"),
            }
        )

    return {
        "count": len(rows),
        "work_items": rows,
        "filters": {
            "text": text,
            "work_item_type": work_item_type,
            "state": state,
            "iteration": iteration,
            "assigned_to_me": assigned_to_me,
            "include_closed": include_closed,
        },
        "matched_iteration_paths": matched_iteration_paths,
        "capped_at": capped,
    }


@tool
def create_work_item(
    work_item_type: str,
    title: str,
    description: str | None = None,
    assigned_to: str | None = None,
    state: str | None = None,
    iteration_path: str | None = None,
    area_path: str | None = None,
    story_points: float | None = None,
    tags: str | None = None,
    parent_id: int | None = None,
) -> dict[str, Any]:
    """Create a work item and optionally link it to a parent."""
    org_url, project, api_version = ado_base_parts()
    type_segment = quote(work_item_type)
    url = f"{org_url}/{project}/_apis/wit/workitems/${type_segment}?api-version={api_version}"

    patch_doc: list[dict[str, Any]] = [{"op": "add", "path": "/fields/System.Title", "value": title}]

    if description:
        patch_doc.append({"op": "add", "path": "/fields/System.Description", "value": description})
    if assigned_to:
        patch_doc.append({"op": "add", "path": "/fields/System.AssignedTo", "value": assigned_to})
    if state:
        patch_doc.append({"op": "add", "path": "/fields/System.State", "value": state})
    if iteration_path:
        patch_doc.append({"op": "add", "path": "/fields/System.IterationPath", "value": iteration_path})
    if area_path:
        patch_doc.append({"op": "add", "path": "/fields/System.AreaPath", "value": area_path})
    if story_points is not None:
        patch_doc.append({"op": "add", "path": "/fields/Microsoft.VSTS.Scheduling.StoryPoints", "value": story_points})
    if tags:
        patch_doc.append({"op": "add", "path": "/fields/System.Tags", "value": tags})
    if parent_id is not None:
        patch_doc.append(
            {
                "op": "add",
                "path": "/relations/-",
                "value": {
                    "rel": "System.LinkTypes.Hierarchy-Reverse",
                    "url": _work_item_reference_url(org_url, project, parent_id, api_version),
                },
            }
        )

    created = request_json("PATCH", url, json_body=patch_doc, headers=auth_headers("application/json-patch+json"))
    fields = created.get("fields", {}) if isinstance(created.get("fields"), dict) else {}
    return {
        "id": created.get("id"),
        "url": created.get("url"),
        "title": fields.get("System.Title", title),
        "state": fields.get("System.State"),
        "work_item_type": fields.get("System.WorkItemType", work_item_type),
    }


@tool
def update_work_item_fields(id: int, fields: dict[str, Any]) -> dict[str, Any]:
    """Update arbitrary work item fields by ID using friendly field names or full field refs."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wit/workitems/{id}?api-version={api_version}"

    patch_doc: list[dict[str, Any]] = []
    for key, value in fields.items():
        field_ref = _map_field_name(str(key))
        patch_doc.append({"op": "add", "path": f"/fields/{field_ref}", "value": value})

    updated = request_json("PATCH", url, json_body=patch_doc, headers=auth_headers("application/json-patch+json"))
    return updated


@tool
def assign_work_item(id: int, assignee: str) -> dict[str, Any]:
    """Assign a work item to a user identity."""
    return update_work_item_fields.invoke({"id": id, "fields": {"System.AssignedTo": assignee}})


@tool
def add_work_item_comment(id: int, comment: str) -> dict[str, Any]:
    """Add a comment to a work item."""
    org_url, project, _ = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wit/workItems/{id}/comments?api-version=7.1-preview.4"
    return request_json("POST", url, json_body={"text": comment})


@tool
def set_work_item_tags(id: int, tags: list[str], mode: str = "append") -> dict[str, Any]:
    """Set or append tags on a work item."""
    clean_tags = [t.strip() for t in tags if t and t.strip()]
    if not clean_tags:
        return {"id": id, "tags": "", "updated": False}

    current = get_work_item_detail.invoke({"id": id, "expand_relations": False})
    current_fields = current.get("fields", {}) if isinstance(current.get("fields"), dict) else {}
    existing_raw = str(current_fields.get("System.Tags", "") or "")
    existing = [t.strip() for t in existing_raw.split(";") if t.strip()]

    if mode.lower() == "replace":
        merged = clean_tags
    else:
        dedup: dict[str, str] = {}
        for tag in [*existing, *clean_tags]:
            dedup[tag.lower()] = tag
        merged = list(dedup.values())

    tag_value = "; ".join(merged)
    updated = update_work_item_fields.invoke({"id": id, "fields": {"System.Tags": tag_value}})
    return {
        "id": id,
        "tags": tag_value,
        "updated": True,
        "result": updated,
    }


@tool
def link_work_items(source_id: int, target_id: int, link_type: str = "System.LinkTypes.Related") -> dict[str, Any]:
    """Create a relation link from source work item to target work item."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wit/workitems/{source_id}?api-version={api_version}"

    patch_doc = [
        {
            "op": "add",
            "path": "/relations/-",
            "value": {
                "rel": link_type,
                "url": _work_item_reference_url(org_url, project, target_id, api_version),
            },
        }
    ]

    result = request_json("PATCH", url, json_body=patch_doc, headers=auth_headers("application/json-patch+json"))
    return {
        "source_id": source_id,
        "target_id": target_id,
        "link_type": link_type,
        "relation_count": len(result.get("relations", [])) if isinstance(result.get("relations"), list) else 0,
    }


@tool
def create_child_task(parent_id: int, title: str, assigned_to: str | None = None) -> dict[str, Any]:
    """Create a Task and link it as a child of the parent work item."""
    return create_work_item.invoke(
        {
            "work_item_type": "Task",
            "title": title,
            "assigned_to": assigned_to,
            "parent_id": parent_id,
        }
    )


@tool
def run_wiql_query(query: str, max_items: int = 200) -> dict[str, Any]:
    """Run an arbitrary WIQL query and return matched work item summaries."""
    org_url, project, api_version = ado_base_parts()
    wiql_url = f"{org_url}/{project}/_apis/wit/wiql?api-version={api_version}"
    capped = max(1, min(max_items, 1000))
    result = request_json("POST", f"{wiql_url}&$top={capped}", json_body={"query": query})
    wiql_items = result.get("workItems", []) if isinstance(result.get("workItems"), list) else []
    ids = [item.get("id") for item in wiql_items if isinstance(item, dict) and item.get("id") is not None]
    if not ids:
        return {"count": 0, "work_items": []}

    batch_url = f"{org_url}/{project}/_apis/wit/workitemsbatch?api-version={api_version}"
    batch = request_json(
        "POST",
        batch_url,
        json_body={"ids": ids[:200], "fields": ["System.Id", "System.Title", "System.State", "System.WorkItemType"]},
    )
    rows = [
        {
            "id": (i.get("fields") or {}).get("System.Id", i.get("id")),
            "title": (i.get("fields") or {}).get("System.Title"),
            "state": (i.get("fields") or {}).get("System.State"),
            "work_item_type": (i.get("fields") or {}).get("System.WorkItemType"),
        }
        for i in batch.get("value", [])
        if isinstance(i, dict)
    ]
    return {"count": len(rows), "work_items": rows}


@tool
def get_work_items_batch(ids: list[int], fields: list[str] | None = None) -> dict[str, Any]:
    """Fetch multiple work items in a single batch call."""
    org_url, project, api_version = ado_base_parts()
    batch_url = f"{org_url}/{project}/_apis/wit/workitemsbatch?api-version={api_version}"
    payload: dict[str, Any] = {"ids": ids[:200]}
    payload["fields"] = fields or [
        "System.Id",
        "System.Title",
        "System.State",
        "System.WorkItemType",
        "System.AssignedTo",
    ]
    data = request_json("POST", batch_url, json_body=payload)
    rows = [i.get("fields", {}) for i in data.get("value", []) if isinstance(i, dict)]
    return {"count": len(rows), "items": rows}


@tool
def list_work_item_comments(id: int, max_items: int = 100) -> dict[str, Any]:
    """List comments on a work item."""
    org_url, project, _ = ado_base_parts()
    top = max(1, min(max_items, 200))
    url = f"{org_url}/{project}/_apis/wit/workItems/{id}/comments?$top={top}&api-version=7.1-preview.4"
    data = request_json("GET", url)
    values = data.get("comments", []) if isinstance(data.get("comments"), list) else []
    items = [
        {
            "id": c.get("id"),
            "text": c.get("text"),
            "created_by": (c.get("createdBy") or {}).get("displayName") if isinstance(c.get("createdBy"), dict) else None,
            "created_date": c.get("createdDate"),
        }
        for c in values
        if isinstance(c, dict)
    ]
    return {"id": id, "count": len(items), "comments": items}


@tool
def delete_work_item(id: int, destroy: bool = False) -> dict[str, Any]:
    """Delete a work item (moves to recycle bin unless destroy=True for permanent removal)."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wit/workitems/{id}?destroy={'true' if destroy else 'false'}&api-version={api_version}"
    request_json("DELETE", url)
    return {"deleted": True, "id": id, "destroyed": destroy}

