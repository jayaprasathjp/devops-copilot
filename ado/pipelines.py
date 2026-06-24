from __future__ import annotations

import re
from typing import Any

import requests
from langchain_core.tools import tool

from core.ado_client import ADOAPIError, ado_base_parts, auth_headers, request_json


@tool
def get_pipeline_status(build_id: int) -> dict[str, Any]:
    """Fetch ADO pipeline build status for a given build id."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/build/builds/{build_id}?api-version={api_version}"
    return request_json("GET", url)


@tool
def trigger_pipeline(definition_id: int, branch: str) -> dict[str, Any]:
    """Trigger an ADO build pipeline for a branch."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/build/builds?api-version={api_version}"

    payload = {
        "definition": {"id": definition_id},
        "sourceBranch": branch if branch.startswith("refs/heads/") else f"refs/heads/{branch}",
    }

    return request_json("POST", url, json_body=payload)


@tool
def diagnose_build_failure(build_id: int) -> dict[str, Any]:
    """Collect build logs and extract error-like lines for troubleshooting."""
    org_url, project, api_version = ado_base_parts()
    logs_url = f"{org_url}/{project}/_apis/build/builds/{build_id}/logs?api-version={api_version}"
    logs_index = request_json("GET", logs_url)

    log_entries = logs_index.get("value", [])
    extracted: list[dict[str, Any]] = []
    pattern = re.compile(r"error|exception|traceback|failed", re.IGNORECASE)

    for entry in log_entries:
        log_url = entry.get("url")
        if not log_url:
            continue

        response = requests.get(log_url, headers=auth_headers(), timeout=30)
        if not response.ok:
            continue

        lines = response.text.splitlines()
        matches = [line for line in lines if pattern.search(line)]

        if matches:
            extracted.append(
                {
                    "log_id": entry.get("id"),
                    "error_lines": matches[:50],
                }
            )

    return {
        "build_id": build_id,
        "error_snippets": extracted,
    }


@tool
def list_pipeline_names(max_items: int = 1000) -> dict[str, Any]:
    """List pipeline definitions in the current project."""
    org_url, project, api_version = ado_base_parts()
    top = max(1, min(max_items, 1000))

    base_url = f"{org_url}/{project}/_apis/build/definitions?api-version={api_version}&$top={top}"
    pipelines: list[dict[str, Any]] = []
    continuation: str | None = None

    while True:
        url = base_url if not continuation else f"{base_url}&continuationToken={continuation}"
        response = requests.get(url, headers=auth_headers(), timeout=30)
        if not response.ok:
            detail = response.text[:1000]
            raise ADOAPIError(f"ADO request failed ({response.status_code}) for {url}: {detail}")

        payload = response.json() if response.text else {}
        values = payload.get("value", [])
        for definition in values:
            pipelines.append(
                {
                    "id": definition.get("id"),
                    "name": definition.get("name"),
                    "path": definition.get("path"),
                    "type": definition.get("type"),
                    "revision": definition.get("revision"),
                    "url": definition.get("url"),
                }
            )

        continuation = response.headers.get("x-ms-continuationtoken")
        if not continuation:
            break

    return {
        "count": len(pipelines),
        "pipelines": pipelines,
    }


@tool
def list_agent_pools(max_items: int = 500) -> dict[str, Any]:
    """List Azure Pipelines agent pools in the organization."""
    org_url, _, _ = ado_base_parts()
    top = max(1, min(max_items, 1000))
    url = f"{org_url}/_apis/distributedtask/pools?$top={top}&api-version=7.1-preview.1"
    data = request_json("GET", url)
    pools = data.get("value", []) if isinstance(data.get("value"), list) else []

    items: list[dict[str, Any]] = []
    for pool in pools:
        if not isinstance(pool, dict):
            continue
        items.append(
            {
                "id": pool.get("id"),
                "name": pool.get("name"),
                "is_hosted": pool.get("isHosted"),
                "pool_type": pool.get("poolType"),
                "size": pool.get("size"),
                "is_legacy": pool.get("isLegacy"),
                "auto_provision": pool.get("autoProvision"),
            }
        )

    return {"count": len(items), "pools": items}


@tool
def list_pool_agents(pool_id: int | None = None, pool_name: str | None = None, include_capabilities: bool = False) -> dict[str, Any]:
    """List agents in a specific Azure Pipelines agent pool by id or name."""
    org_url, _, _ = ado_base_parts()

    if pool_id is None and not pool_name:
        raise ADOAPIError("Provide either pool_id or pool_name.")

    resolved_pool_id = pool_id
    resolved_pool_name = pool_name

    if resolved_pool_id is None:
        pools_result = list_agent_pools.invoke({"max_items": 1000})
        pools = pools_result.get("pools", []) if isinstance(pools_result.get("pools"), list) else []
        lookup = (pool_name or "").strip().lower()
        match = next(
            (
                p
                for p in pools
                if isinstance(p, dict) and str(p.get("name", "")).strip().lower() == lookup
            ),
            None,
        )
        if not match:
            raise ADOAPIError(f"Agent pool '{pool_name}' not found.")
        resolved_pool_id = int(match.get("id"))
        resolved_pool_name = str(match.get("name"))

    url = (
        f"{org_url}/_apis/distributedtask/pools/{resolved_pool_id}/agents"
        f"?includeCapabilities={'true' if include_capabilities else 'false'}&api-version=7.1-preview.1"
    )
    data = request_json("GET", url)
    agents = data.get("value", []) if isinstance(data.get("value"), list) else []

    items: list[dict[str, Any]] = []
    for agent in agents:
        if not isinstance(agent, dict):
            continue
        cap = agent.get("systemCapabilities") if include_capabilities else None
        items.append(
            {
                "id": agent.get("id"),
                "name": agent.get("name"),
                "version": agent.get("version"),
                "os_description": agent.get("osDescription"),
                "enabled": agent.get("enabled"),
                "status": agent.get("status"),
                "provisioning_state": agent.get("provisioningState"),
                "assigned_request": agent.get("assignedRequest"),
                "capabilities": cap,
            }
        )

    return {
        "pool_id": resolved_pool_id,
        "pool_name": resolved_pool_name,
        "count": len(items),
        "agents": items,
    }


@tool
def list_agents_used_by_run(build_id: int) -> dict[str, Any]:
    """List pipeline agents used by a specific build run via timeline records."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/build/builds/{build_id}/timeline?api-version={api_version}"
    data = request_json("GET", url)
    records = data.get("records", []) if isinstance(data.get("records"), list) else []

    seen: set[str] = set()
    agents: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, dict):
            continue

        worker_name = record.get("workerName")
        queue_name = record.get("queueName")
        identifier = str(worker_name or queue_name or "").strip()
        if not identifier:
            continue
        marker = identifier.lower()
        if marker in seen:
            continue
        seen.add(marker)

        agents.append(
            {
                "name": worker_name or queue_name,
                "record_type": record.get("type"),
                "queue_name": queue_name,
                "start_time": record.get("startTime"),
                "finish_time": record.get("finishTime"),
                "result": record.get("result"),
            }
        )

    return {
        "build_id": build_id,
        "count": len(agents),
        "agents": agents,
    }


@tool
def list_builds(definition_id: int | None = None, status: str | None = None, max_items: int = 50) -> dict[str, Any]:
    """List recent builds, optionally filtered by definition id and status (inProgress|completed|...)."""
    org_url, project, api_version = ado_base_parts()
    top = max(1, min(max_items, 500))
    params = [f"$top={top}", "queryOrder=queueTimeDescending"]
    if definition_id is not None:
        params.append(f"definitions={definition_id}")
    if status:
        params.append(f"statusFilter={status}")
    url = f"{org_url}/{project}/_apis/build/builds?{'&'.join(params)}&api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": b.get("id"),
            "build_number": b.get("buildNumber"),
            "status": b.get("status"),
            "result": b.get("result"),
            "definition": (b.get("definition") or {}).get("name") if isinstance(b.get("definition"), dict) else None,
            "source_branch": b.get("sourceBranch"),
            "queue_time": b.get("queueTime"),
        }
        for b in values
        if isinstance(b, dict)
    ]
    return {"count": len(items), "definition_id": definition_id, "status": status, "builds": items}


@tool
def cancel_build(build_id: int) -> dict[str, Any]:
    """Cancel an in-progress build."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/build/builds/{build_id}?api-version={api_version}"
    return request_json("PATCH", url, json_body={"status": "cancelling"})


@tool
def retry_build(build_id: int) -> dict[str, Any]:
    """Re-queue a build using the same definition and source branch as an existing build."""
    org_url, project, api_version = ado_base_parts()
    detail = request_json("GET", f"{org_url}/{project}/_apis/build/builds/{build_id}?api-version={api_version}")
    definition = detail.get("definition", {}) if isinstance(detail.get("definition"), dict) else {}
    definition_id = definition.get("id")
    source_branch = detail.get("sourceBranch", "refs/heads/dev")
    if definition_id is None:
        return {"retried": False, "error": f"Could not resolve definition for build {build_id}."}
    queue_url = f"{org_url}/{project}/_apis/build/builds?api-version={api_version}"
    payload = {"definition": {"id": definition_id}, "sourceBranch": source_branch}
    result = request_json("POST", queue_url, json_body=payload)
    return {"retried": True, "source_build_id": build_id, "new_build_id": result.get("id"), "result": result}


@tool
def list_build_artifacts(build_id: int) -> dict[str, Any]:
    """List artifacts produced by a build."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/build/builds/{build_id}/artifacts?api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": a.get("id"),
            "name": a.get("name"),
            "type": (a.get("resource") or {}).get("type") if isinstance(a.get("resource"), dict) else None,
            "download_url": (a.get("resource") or {}).get("downloadUrl") if isinstance(a.get("resource"), dict) else None,
        }
        for a in values
        if isinstance(a, dict)
    ]
    return {"build_id": build_id, "count": len(items), "artifacts": items}


@tool
def get_build_changes(build_id: int, max_items: int = 100) -> dict[str, Any]:
    """List the source changes (commits) associated with a build."""
    org_url, project, api_version = ado_base_parts()
    top = max(1, min(max_items, 500))
    url = f"{org_url}/{project}/_apis/build/builds/{build_id}/changes?$top={top}&api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": c.get("id"),
            "message": c.get("message"),
            "author": (c.get("author") or {}).get("displayName") if isinstance(c.get("author"), dict) else None,
            "timestamp": c.get("timestamp"),
        }
        for c in values
        if isinstance(c, dict)
    ]
    return {"build_id": build_id, "count": len(items), "changes": items}


@tool
def get_build_definition(definition_id: int) -> dict[str, Any]:
    """Get full details of a build/pipeline definition, including repository and process."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/build/definitions/{definition_id}?api-version={api_version}"
    data = request_json("GET", url)
    repo = data.get("repository", {}) if isinstance(data.get("repository"), dict) else {}
    return {
        "id": data.get("id"),
        "name": data.get("name"),
        "path": data.get("path"),
        "revision": data.get("revision"),
        "repository": {"name": repo.get("name"), "type": repo.get("type"), "default_branch": repo.get("defaultBranch")},
        "queue": (data.get("queue") or {}).get("name") if isinstance(data.get("queue"), dict) else None,
    }
