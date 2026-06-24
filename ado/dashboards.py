from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json
from ado.teams import resolve_team


@tool
def list_dashboards(team_name: str | None = None) -> dict[str, Any]:
    """List dashboards for a team in the current project."""
    org_url, project, _ = ado_base_parts()
    team = resolve_team(team_name)
    url = f"{org_url}/{project}/{team}/_apis/dashboard/dashboards?api-version=7.1-preview.3"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else data.get("dashboardEntries", [])
    if not isinstance(values, list):
        values = []
    items = [
        {
            "id": d.get("id"),
            "name": d.get("name"),
            "description": d.get("description"),
            "widget_count": len(d.get("widgets", []) if isinstance(d.get("widgets"), list) else []),
        }
        for d in values
        if isinstance(d, dict)
    ]
    return {"team": team, "count": len(items), "dashboards": items}


@tool
def get_dashboard_widgets(dashboard_id: str, team_name: str | None = None) -> dict[str, Any]:
    """Get the widgets configured on a dashboard."""
    org_url, project, _ = ado_base_parts()
    team = resolve_team(team_name)
    url = f"{org_url}/{project}/{team}/_apis/dashboard/dashboards/{dashboard_id}?api-version=7.1-preview.3"
    data = request_json("GET", url)
    widgets = data.get("widgets", []) if isinstance(data.get("widgets"), list) else []
    items = [
        {
            "id": w.get("id"),
            "name": w.get("name"),
            "contribution_id": w.get("contributionId"),
            "size": {"row": (w.get("size") or {}).get("rowSpan"), "col": (w.get("size") or {}).get("columnSpan")} if isinstance(w.get("size"), dict) else None,
        }
        for w in widgets
        if isinstance(w, dict)
    ]
    return {"dashboard_id": dashboard_id, "count": len(items), "widgets": items}
