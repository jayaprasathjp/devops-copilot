from __future__ import annotations

from typing import Any
from urllib.parse import quote

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json, resolve_repo_id


@tool
def list_repositories(max_items: int = 200) -> dict[str, Any]:
    """List Git repositories in the current project."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/git/repositories?api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": r.get("id"),
            "name": r.get("name"),
            "default_branch": r.get("defaultBranch"),
            "size": r.get("size"),
            "web_url": r.get("webUrl"),
            "is_disabled": r.get("isDisabled"),
        }
        for r in values[: max(1, min(max_items, 1000))]
        if isinstance(r, dict)
    ]
    return {"count": len(items), "repositories": items}


@tool
def list_branches(repo: str | None = None, max_items: int = 200) -> dict[str, Any]:
    """List branches for a repository (defaults to the configured repo)."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    top = max(1, min(max_items, 1000))
    url = (
        f"{org_url}/{project}/_apis/git/repositories/{repo_id}/refs"
        f"?filter=heads/&$top={top}&api-version={api_version}"
    )
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "name": str(r.get("name", "")).replace("refs/heads/", ""),
            "object_id": r.get("objectId"),
            "creator": (r.get("creator") or {}).get("displayName") if isinstance(r.get("creator"), dict) else None,
        }
        for r in values
        if isinstance(r, dict)
    ]
    return {"repo": repo_id, "count": len(items), "branches": items}


@tool
def create_branch(new_branch: str, source_branch: str = "dev", repo: str | None = None) -> dict[str, Any]:
    """Create a new branch from the tip of an existing source branch."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()

    source_ref = source_branch if source_branch.startswith("refs/heads/") else f"refs/heads/{source_branch}"
    refs_url = (
        f"{org_url}/{project}/_apis/git/repositories/{repo_id}/refs"
        f"?filter={quote(source_ref[len('refs/'):])}&api-version={api_version}"
    )
    refs = request_json("GET", refs_url)
    values = refs.get("value", []) if isinstance(refs.get("value"), list) else []
    if not values:
        return {"created": False, "error": f"Source branch '{source_branch}' not found."}
    object_id = values[0].get("objectId")

    new_ref = new_branch if new_branch.startswith("refs/heads/") else f"refs/heads/{new_branch}"
    create_url = f"{org_url}/{project}/_apis/git/repositories/{repo_id}/refs?api-version={api_version}"
    payload = [{"name": new_ref, "oldObjectId": "0" * 40, "newObjectId": object_id}]
    result = request_json("POST", create_url, json_body=payload)
    return {"created": True, "branch": new_branch, "source": source_branch, "result": result}


@tool
def list_commits(repo: str | None = None, branch: str | None = None, max_items: int = 50) -> dict[str, Any]:
    """List recent commits for a repository, optionally scoped to a branch."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    top = max(1, min(max_items, 500))
    params = [f"searchCriteria.$top={top}"]
    if branch:
        params.append(f"searchCriteria.itemVersion.version={quote(branch)}")
    url = f"{org_url}/{project}/_apis/git/repositories/{repo_id}/commits?{'&'.join(params)}&api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "commit_id": c.get("commitId"),
            "author": (c.get("author") or {}).get("name") if isinstance(c.get("author"), dict) else None,
            "date": (c.get("author") or {}).get("date") if isinstance(c.get("author"), dict) else None,
            "comment": c.get("comment"),
        }
        for c in values
        if isinstance(c, dict)
    ]
    return {"repo": repo_id, "count": len(items), "commits": items}


@tool
def list_pull_requests(status: str = "active", repo: str | None = None, max_items: int = 100) -> dict[str, Any]:
    """List pull requests (status: active|completed|abandoned|all)."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    top = max(1, min(max_items, 500))
    url = (
        f"{org_url}/{project}/_apis/git/repositories/{repo_id}/pullrequests"
        f"?searchCriteria.status={status}&$top={top}&api-version={api_version}"
    )
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": p.get("pullRequestId"),
            "title": p.get("title"),
            "status": p.get("status"),
            "created_by": (p.get("createdBy") or {}).get("displayName") if isinstance(p.get("createdBy"), dict) else None,
            "source": str(p.get("sourceRefName", "")).replace("refs/heads/", ""),
            "target": str(p.get("targetRefName", "")).replace("refs/heads/", ""),
        }
        for p in values
        if isinstance(p, dict)
    ]
    return {"repo": repo_id, "status": status, "count": len(items), "pull_requests": items}


@tool
def get_pull_request(pull_request_id: int, repo: str | None = None) -> dict[str, Any]:
    """Get details for a single pull request."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    url = f"{org_url}/{project}/_apis/git/repositories/{repo_id}/pullrequests/{pull_request_id}?api-version={api_version}"
    return request_json("GET", url)


@tool
def add_pull_request_reviewer(pull_request_id: int, reviewer_id: str, repo: str | None = None, required: bool = False) -> dict[str, Any]:
    """Add a reviewer (by identity id) to a pull request."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    url = (
        f"{org_url}/{project}/_apis/git/repositories/{repo_id}/pullrequests/{pull_request_id}"
        f"/reviewers/{reviewer_id}?api-version={api_version}"
    )
    payload = {"vote": 0, "isRequired": required}
    return request_json("PUT", url, json_body=payload)


@tool
def set_pull_request_vote(pull_request_id: int, reviewer_id: str, vote: int, repo: str | None = None) -> dict[str, Any]:
    """Cast a PR vote for a reviewer. vote: 10 approve, 5 approve-with-suggestions, 0 reset, -5 wait, -10 reject."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    url = (
        f"{org_url}/{project}/_apis/git/repositories/{repo_id}/pullrequests/{pull_request_id}"
        f"/reviewers/{reviewer_id}?api-version={api_version}"
    )
    return request_json("PUT", url, json_body={"vote": vote})


@tool
def complete_pull_request(pull_request_id: int, repo: str | None = None, delete_source_branch: bool = True, merge_strategy: str = "squash") -> dict[str, Any]:
    """Complete (merge) a pull request. merge_strategy: noFastForward|squash|rebase|rebaseMerge."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    pr_url = f"{org_url}/{project}/_apis/git/repositories/{repo_id}/pullrequests/{pull_request_id}?api-version={api_version}"
    current = request_json("GET", pr_url)
    last_merge_commit = current.get("lastMergeSourceCommit")
    payload: dict[str, Any] = {
        "status": "completed",
        "lastMergeSourceCommit": last_merge_commit,
        "completionOptions": {
            "deleteSourceBranch": delete_source_branch,
            "mergeStrategy": merge_strategy,
        },
    }
    return request_json("PATCH", pr_url, json_body=payload)


@tool
def abandon_pull_request(pull_request_id: int, repo: str | None = None) -> dict[str, Any]:
    """Abandon a pull request."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    url = f"{org_url}/{project}/_apis/git/repositories/{repo_id}/pullrequests/{pull_request_id}?api-version={api_version}"
    return request_json("PATCH", url, json_body={"status": "abandoned"})


@tool
def add_pull_request_comment(pull_request_id: int, comment: str, repo: str | None = None) -> dict[str, Any]:
    """Add a new comment thread to a pull request."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    url = (
        f"{org_url}/{project}/_apis/git/repositories/{repo_id}/pullrequests/{pull_request_id}"
        f"/threads?api-version={api_version}"
    )
    payload = {"comments": [{"parentCommentId": 0, "content": comment, "commentType": "text"}], "status": "active"}
    return request_json("POST", url, json_body=payload)


@tool
def list_branch_policies(repo: str | None = None) -> dict[str, Any]:
    """List branch policy configurations for the project."""
    org_url, project, api_version = ado_base_parts()
    repo_id = repo or resolve_repo_id()
    url = f"{org_url}/{project}/_apis/policy/configurations?api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": c.get("id"),
            "type": (c.get("type") or {}).get("displayName") if isinstance(c.get("type"), dict) else None,
            "is_enabled": c.get("isEnabled"),
            "is_blocking": c.get("isBlocking"),
        }
        for c in values
        if isinstance(c, dict)
    ]
    return {"repo": repo_id, "count": len(items), "policies": items}
