from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json


def _feeds_org_url(org_url: str) -> str:
    if "dev.azure.com/" in org_url:
        return org_url.replace("https://dev.azure.com/", "https://feeds.dev.azure.com/")
    return org_url


@tool
def list_feeds() -> dict[str, Any]:
    """List Azure Artifacts feeds in the project."""
    org_url, project, _ = ado_base_parts()
    feeds_url = _feeds_org_url(org_url)
    url = f"{feeds_url}/{project}/_apis/packaging/feeds?api-version=7.1-preview.1"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": f.get("id"),
            "name": f.get("name"),
            "description": f.get("description"),
            "upstream_enabled": f.get("upstreamEnabled"),
        }
        for f in values
        if isinstance(f, dict)
    ]
    return {"count": len(items), "feeds": items}


@tool
def list_feed_packages(feed_id: str, max_items: int = 200) -> dict[str, Any]:
    """List packages in an Azure Artifacts feed."""
    org_url, project, _ = ado_base_parts()
    feeds_url = _feeds_org_url(org_url)
    top = max(1, min(max_items, 1000))
    url = (
        f"{feeds_url}/{project}/_apis/packaging/Feeds/{feed_id}/packages"
        f"?$top={top}&api-version=7.1-preview.1"
    )
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": p.get("id"),
            "name": p.get("name"),
            "protocol_type": p.get("protocolType"),
            "is_deleted": p.get("isDeleted"),
        }
        for p in values
        if isinstance(p, dict)
    ]
    return {"feed_id": feed_id, "count": len(items), "packages": items}


@tool
def list_package_versions(feed_id: str, package_id: str, max_items: int = 100) -> dict[str, Any]:
    """List versions for a package in an Azure Artifacts feed."""
    org_url, project, _ = ado_base_parts()
    feeds_url = _feeds_org_url(org_url)
    top = max(1, min(max_items, 500))
    url = (
        f"{feeds_url}/{project}/_apis/packaging/Feeds/{feed_id}/Packages/{package_id}/versions"
        f"?$top={top}&api-version=7.1-preview.1"
    )
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": v.get("id"),
            "version": v.get("version"),
            "is_latest": v.get("isLatest"),
            "publish_date": v.get("publishDate"),
        }
        for v in values
        if isinstance(v, dict)
    ]
    return {"feed_id": feed_id, "package_id": package_id, "count": len(items), "versions": items}
