from __future__ import annotations

import re
from typing import Any

from langchain_core.tools import tool

from core.ado_client import ADOAPIError, ado_base_parts, auth_headers, build_assignee_wiql_clauses, build_iteration_wiql_clause, request_json


@tool
def get_my_active_stories(
    iteration: str | None = None,
    assigned_to_me: bool = True,
    assigned_to_user: str | None = None,
    include_closed: bool = False,
    max_items: int = 5000,
) -> dict[str, Any]:
    """Query user stories in ADO. Use assigned_to_user for fuzzy person name search."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wit/wiql?api-version={api_version}"

    where_parts = ["[System.WorkItemType] = 'User Story'"]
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

    where_clause = " AND ".join(where_parts)
    wiql = {
        "query": (
            "SELECT [System.Id], [System.Title], [System.State] "
            "FROM WorkItems "
            f"WHERE {where_clause} "
            "ORDER BY [System.ChangedDate] DESC"
        )
    }

    capped = max(1, min(max_items, 5000))
    query_result = request_json("POST", f"{url}&$top={capped}", json_body=wiql)
    wiql_items = query_result.get("workItems", [])

    if not wiql_items:
        return {
            "count": 0,
            "iteration_filter": iteration,
            "work_items": [],
        }

    ids = [item.get("id") for item in wiql_items if item.get("id") is not None]
    batch_url = f"{org_url}/{project}/_apis/wit/workitemsbatch?api-version={api_version}"
    batch_payload = {
        "ids": ids,
        "fields": [
            "System.Id",
            "System.Title",
            "System.State",
            "System.IterationPath",
            "System.AssignedTo",
        ],
    }
    details = request_json("POST", batch_url, json_body=batch_payload)

    normalized_iteration = iteration.lower().strip() if iteration else None
    filtered_items: list[dict[str, Any]] = []
    for item in details.get("value", []):
        fields = item.get("fields", {}) if isinstance(item.get("fields"), dict) else {}
        iteration_path = str(fields.get("System.IterationPath", ""))

        if normalized_iteration and normalized_iteration not in iteration_path.lower():
            continue

        work_id = fields.get("System.Id", item.get("id"))
        raw_assignee = fields.get("System.AssignedTo")
        assigned_to = (
            raw_assignee.get("displayName") if isinstance(raw_assignee, dict)
            else str(raw_assignee) if isinstance(raw_assignee, str) and raw_assignee.strip()
            else None
        )
        filtered_items.append(
            {
                "id": work_id,
                "title": fields.get("System.Title"),
                "state": fields.get("System.State"),
                "iteration_path": iteration_path,
                "assigned_to": assigned_to,
                "url": f"{org_url}/{project}/_apis/wit/workItems/{work_id}",
            }
        )

    return {
        "count": len(filtered_items),
        "iteration_filter": iteration,
        "matched_iteration_paths": matched_iteration_paths,
        "assigned_to_me": assigned_to_me,
        "include_closed": include_closed,
        "capped_at": capped,
        "work_items": filtered_items,
    }


@tool
def get_points_summary(
    iteration: str | None = None,
    assigned_to_me: bool = True,
    assigned_to_user: str | None = None,
    include_closed: bool = False,
    include_item_types: list[str] | None = None,
    max_items: int = 5000,
) -> dict[str, Any]:
    """Get Story Points summary for work items. Pass assigned_to_user to query by a specific person's name."""
    org_url, project, api_version = ado_base_parts()
    wiql_url = f"{org_url}/{project}/_apis/wit/wiql?api-version={api_version}"

    types = include_item_types or ["User Story", "Bug"]
    if not types:
        raise ADOAPIError("include_item_types cannot be empty.")

    type_conditions = [f"[System.WorkItemType] = '{t.replace(chr(39), chr(39) + chr(39))}'" for t in types]
    where_parts = ["(" + " OR ".join(type_conditions) + ")"]

    if assigned_to_user:
        # Split into per-token CONTAINS clauses for fuzzy matching of partial names,
        # display names with suffixes like "(GDAP)" or "<email>".
        where_parts.extend(build_assignee_wiql_clauses(assigned_to_user))
    elif assigned_to_me:
        where_parts.append("[System.AssignedTo] = @Me")
    if not include_closed:
        where_parts.append("[System.State] <> 'Closed'")

    matched_iteration_paths: list[str] = []
    iteration_clause, matched_iteration_paths = build_iteration_wiql_clause(iteration)
    if iteration_clause:
        where_parts.append(iteration_clause)

    where_clause = " AND ".join(where_parts)
    wiql = {
        "query": (
            "SELECT [System.Id], [System.Title], [System.State] "
            "FROM WorkItems "
            f"WHERE {where_clause} "
            "ORDER BY [System.ChangedDate] DESC"
        )
    }

    capped = max(1, min(max_items, 5000))
    query_result = request_json("POST", f"{wiql_url}&$top={capped}", json_body=wiql)
    wiql_items = query_result.get("workItems", [])

    if not wiql_items:
        return {
            "count": 0,
            "total_story_points": 0.0,
            "iteration_filter": iteration,
            "matched_iteration_paths": matched_iteration_paths,
            "assigned_to_me": assigned_to_me,
            "include_closed": include_closed,
            "item_types": types,
            "items": [],
        }

    ids = [item.get("id") for item in wiql_items if item.get("id") is not None]
    batch_url = f"{org_url}/{project}/_apis/wit/workitemsbatch?api-version={api_version}"
    batch_payload = {
        "ids": ids,
        "fields": [
            "System.Id",
            "System.Title",
            "System.State",
            "System.WorkItemType",
            "System.IterationPath",
            "Microsoft.VSTS.Scheduling.StoryPoints",
        ],
    }
    details = request_json("POST", batch_url, json_body=batch_payload)

    items: list[dict[str, Any]] = []
    total_story_points = 0.0
    for item in details.get("value", []):
        fields = item.get("fields", {}) if isinstance(item.get("fields"), dict) else {}
        points_raw = fields.get("Microsoft.VSTS.Scheduling.StoryPoints")
        points = float(points_raw) if isinstance(points_raw, (int, float)) else 0.0
        total_story_points += points

        items.append(
            {
                "id": fields.get("System.Id", item.get("id")),
                "title": fields.get("System.Title"),
                "state": fields.get("System.State"),
                "work_item_type": fields.get("System.WorkItemType"),
                "iteration_path": fields.get("System.IterationPath"),
                "story_points": points,
            }
        )

    return {
        "count": len(items),
        "total_story_points": total_story_points,
        "iteration_filter": iteration,
        "matched_iteration_paths": matched_iteration_paths,
        "assigned_to_me": assigned_to_me,
        "assigned_to_user": assigned_to_user,
        "include_closed": include_closed,
        "item_types": types,
        "capped_at": capped,
        "items": items,
    }


@tool
def get_story_subtasks(parent_ids: list[int], include_all_states: bool = True) -> dict[str, Any]:
    """Fetch direct child tasks (subtasks) for the provided parent story IDs."""
    org_url, project, api_version = ado_base_parts()

    child_to_parent: dict[int, int] = {}
    for parent_id in parent_ids:
        parent_url = f"{org_url}/{project}/_apis/wit/workitems/{parent_id}?$expand=relations&api-version={api_version}"
        parent = request_json("GET", parent_url)
        relations = parent.get("relations", [])
        for rel in relations:
            if rel.get("rel") != "System.LinkTypes.Hierarchy-Forward":
                continue
            rel_url = str(rel.get("url", ""))
            id_match = re.search(r"/workItems/(\d+)$", rel_url)
            if not id_match:
                continue
            child_id = int(id_match.group(1))
            child_to_parent[child_id] = parent_id

    child_ids = sorted(child_to_parent.keys())
    if not child_ids:
        return {
            "parent_ids": parent_ids,
            "count": 0,
            "tasks": [],
        }

    batch_url = f"{org_url}/{project}/_apis/wit/workitemsbatch?api-version={api_version}"
    details = request_json("POST", batch_url, json_body={"ids": child_ids})

    tasks: list[dict[str, Any]] = []
    for item in details.get("value", []):
        fields = item.get("fields", {}) if isinstance(item.get("fields"), dict) else {}
        work_type = str(fields.get("System.WorkItemType", ""))
        state = str(fields.get("System.State", ""))

        if work_type.lower() != "task":
            continue
        if not include_all_states and state.lower() in {"closed", "done", "removed"}:
            continue

        task_id = int(item.get("id"))
        tasks.append(
            {
                "id": task_id,
                "parent_id": child_to_parent.get(task_id),
                "title": fields.get("System.Title"),
                "state": state,
                "original_estimate": fields.get("Microsoft.VSTS.Scheduling.OriginalEstimate"),
                "completed_work": fields.get("Microsoft.VSTS.Scheduling.CompletedWork"),
                "remaining_work": fields.get("Microsoft.VSTS.Scheduling.RemainingWork"),
                "url": f"{org_url}/{project}/_apis/wit/workItems/{task_id}",
                "fields": fields,
            }
        )

    return {
        "parent_ids": parent_ids,
        "count": len(tasks),
        "include_all_states": include_all_states,
        "tasks": tasks,
    }


@tool
def update_work_item_status(id: int, status: str) -> dict[str, Any]:
    """Transition an ADO work item to a new state."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wit/workitems/{id}?api-version={api_version}"
    patch_doc = [{"op": "add", "path": "/fields/System.State", "value": status}]
    return request_json("PATCH", url, json_body=patch_doc, headers=auth_headers("application/json-patch+json"))
