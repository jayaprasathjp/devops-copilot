from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, optional_env, request_json


def resolve_team(team_name: str | None) -> str:
    """Return the explicit team, else ADO_TEAM env. Raises if neither is configured."""
    if team_name and team_name.strip():
        return team_name.strip()
    env_team = optional_env("ADO_TEAM")
    if env_team and env_team.strip():
        return env_team.strip()
    raise ValueError(
        "No team name provided and ADO_TEAM is not set in the environment. "
        "Add ADO_TEAM=<your-team-name> to your .env file."
    )


@tool
def list_team_iterations(team_name: str | None = None, timeframe: str = "current") -> dict[str, Any]:
    """List team iterations (sprints) for a team. timeframe: current|future|past."""
    org_url, project, api_version = ado_base_parts()
    team = resolve_team(team_name)
    tf = timeframe.strip().lower() if timeframe else "current"
    if tf not in {"current", "future", "past"}:
        tf = "current"

    url = f"{org_url}/{project}/{team}/_apis/work/teamsettings/iterations?$timeframe={tf}&api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    items = [
        {
            "id": it.get("id"),
            "name": it.get("name"),
            "path": it.get("path"),
            "start_date": (it.get("attributes") or {}).get("startDate") if isinstance(it.get("attributes"), dict) else None,
            "finish_date": (it.get("attributes") or {}).get("finishDate") if isinstance(it.get("attributes"), dict) else None,
        }
        for it in values
        if isinstance(it, dict)
    ]

    return {"team": team, "timeframe": tf, "count": len(items), "iterations": items}


@tool
def get_iteration_capacities(iteration_id: str, team_name: str | None = None) -> dict[str, Any]:
    """Get team member capacities for an iteration."""
    org_url, project, api_version = ado_base_parts()
    team = resolve_team(team_name)

    url = f"{org_url}/{project}/{team}/_apis/work/teamsettings/iterations/{iteration_id}/capacities?api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    members: list[dict[str, Any]] = []
    for row in values:
        if not isinstance(row, dict):
            continue
        team_member = row.get("teamMember") if isinstance(row.get("teamMember"), dict) else {}
        activities = row.get("activities", []) if isinstance(row.get("activities"), list) else []

        member_row = {
            "member": team_member.get("displayName") or team_member.get("id"),
            "days_off_count": len(row.get("daysOff", []) if isinstance(row.get("daysOff"), list) else []),
            "activities": [
                {
                    "name": a.get("name"),
                    "capacity_per_day": a.get("capacityPerDay"),
                }
                for a in activities
                if isinstance(a, dict)
            ],
        }
        members.append(member_row)

    return {
        "team": team,
        "iteration_id": iteration_id,
        "count": len(members),
        "capacities": members,
    }


@tool
def list_team_members(team_name: str | None = None, max_items: int = 500) -> dict[str, Any]:
    """List the members (people) of an Azure DevOps team."""
    org_url, project, api_version = ado_base_parts()
    team = resolve_team(team_name)
    top = max(1, min(max_items, 1000))
    url = f"{org_url}/_apis/projects/{project}/teams/{team}/members?$top={top}&api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    members: list[dict[str, Any]] = []
    for row in values:
        if not isinstance(row, dict):
            continue
        identity = row.get("identity") if isinstance(row.get("identity"), dict) else {}
        members.append(
            {
                "display_name": identity.get("displayName"),
                "unique_name": identity.get("uniqueName"),
                "id": identity.get("id"),
                "is_team_admin": row.get("isTeamAdmin", False),
            }
        )

    return {"team": team, "count": len(members), "members": members}
