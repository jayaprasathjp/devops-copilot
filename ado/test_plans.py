from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json


@tool
def list_test_plans(max_items: int = 200) -> dict[str, Any]:
    """List test plans in the current project."""
    org_url, project, _ = ado_base_parts()
    top = max(1, min(max_items, 500))
    url = f"{org_url}/{project}/_apis/testplan/plans?$top={top}&api-version=7.1-preview.1"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    items = [
        {
            "id": p.get("id"),
            "name": p.get("name"),
            "state": p.get("state"),
            "area_path": p.get("areaPath"),
            "iteration": p.get("iteration"),
        }
        for p in values
        if isinstance(p, dict)
    ]
    return {"count": len(items), "plans": items}


@tool
def list_test_suites(plan_id: int, max_items: int = 500) -> dict[str, Any]:
    """List test suites for a test plan."""
    org_url, project, _ = ado_base_parts()
    top = max(1, min(max_items, 1000))
    url = f"{org_url}/{project}/_apis/testplan/Plans/{plan_id}/suites?$top={top}&api-version=7.1-preview.1"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    items = [
        {
            "id": s.get("id"),
            "name": s.get("name"),
            "suite_type": s.get("suiteType"),
            "parent_suite": (s.get("parent") or {}).get("id") if isinstance(s.get("parent"), dict) else None,
        }
        for s in values
        if isinstance(s, dict)
    ]
    return {"plan_id": plan_id, "count": len(items), "suites": items}


@tool
def list_test_cases(plan_id: int, suite_id: int, max_items: int = 500) -> dict[str, Any]:
    """List test cases in a test suite."""
    org_url, project, _ = ado_base_parts()
    top = max(1, min(max_items, 1000))
    url = (
        f"{org_url}/{project}/_apis/testplan/Plans/{plan_id}/Suites/{suite_id}/TestCase"
        f"?$top={top}&api-version=7.1-preview.3"
    )
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": (c.get("workItem") or {}).get("id") if isinstance(c.get("workItem"), dict) else None,
            "name": (c.get("workItem") or {}).get("name") if isinstance(c.get("workItem"), dict) else None,
        }
        for c in values
        if isinstance(c, dict)
    ]
    return {"plan_id": plan_id, "suite_id": suite_id, "count": len(items), "test_cases": items}


@tool
def list_test_runs(max_items: int = 200) -> dict[str, Any]:
    """List test runs in the current project."""
    org_url, project, api_version = ado_base_parts()
    top = max(1, min(max_items, 500))
    url = f"{org_url}/{project}/_apis/test/runs?$top={top}&api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    items = [
        {
            "id": r.get("id"),
            "name": r.get("name"),
            "state": r.get("state"),
            "outcome": r.get("outcome"),
            "total_tests": r.get("totalTests"),
            "incomplete_tests": r.get("incompleteTests"),
        }
        for r in values
        if isinstance(r, dict)
    ]
    return {"count": len(items), "runs": items}


@tool
def get_test_run_results(run_id: int, max_items: int = 500) -> dict[str, Any]:
    """Get results for a test run."""
    org_url, project, api_version = ado_base_parts()
    top = max(1, min(max_items, 1000))
    url = f"{org_url}/{project}/_apis/test/runs/{run_id}/results?$top={top}&api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []

    items = [
        {
            "id": r.get("id"),
            "test_case_title": r.get("testCaseTitle"),
            "outcome": r.get("outcome"),
            "state": r.get("state"),
            "duration_ms": r.get("durationInMs"),
            "automated_test_name": r.get("automatedTestName"),
        }
        for r in values
        if isinstance(r, dict)
    ]

    summary = {
        "passed": sum(1 for i in items if str(i.get("outcome", "")).lower() == "passed"),
        "failed": sum(1 for i in items if str(i.get("outcome", "")).lower() == "failed"),
        "not_executed": sum(1 for i in items if str(i.get("outcome", "")).lower() in {"none", "notexecuted"}),
    }

    return {"run_id": run_id, "count": len(items), "summary": summary, "results": items}
