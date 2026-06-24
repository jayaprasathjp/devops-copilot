from __future__ import annotations

from typing import Any
from urllib.parse import quote

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json


@tool
def list_wikis() -> dict[str, Any]:
    """List wikis in the current project."""
    org_url, project, api_version = ado_base_parts()
    url = f"{org_url}/{project}/_apis/wiki/wikis?api-version={api_version}"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": w.get("id"),
            "name": w.get("name"),
            "type": w.get("type"),
            "mapped_path": w.get("mappedPath"),
            "remote_url": w.get("remoteUrl"),
        }
        for w in values
        if isinstance(w, dict)
    ]
    return {"count": len(items), "wikis": items}


@tool
def list_wiki_pages(wiki_id: str, path: str = "/", max_items: int = 200) -> dict[str, Any]:
    """List wiki pages under a path for a given wiki."""
    org_url, project, api_version = ado_base_parts()
    top = max(1, min(max_items, 1000))
    url = (
        f"{org_url}/{project}/_apis/wiki/wikis/{wiki_id}/pages"
        f"?path={quote(path)}&recursionLevel=oneLevel&$top={top}&api-version={api_version}"
    )
    data = request_json("GET", url)
    sub_pages = data.get("subPages", []) if isinstance(data.get("subPages"), list) else []
    items = [
        {"path": p.get("path"), "order": p.get("order"), "is_parent": p.get("isParentPage")}
        for p in sub_pages
        if isinstance(p, dict)
    ]
    return {"wiki_id": wiki_id, "path": path, "count": len(items), "pages": items}


@tool
def get_wiki_page(wiki_id: str, path: str) -> dict[str, Any]:
    """Get the content of a wiki page by path."""
    org_url, project, api_version = ado_base_parts()
    url = (
        f"{org_url}/{project}/_apis/wiki/wikis/{wiki_id}/pages"
        f"?path={quote(path)}&includeContent=true&api-version={api_version}"
    )
    data = request_json("GET", url)
    return {"path": data.get("path", path), "content": data.get("content"), "id": data.get("id")}


@tool
def create_or_update_wiki_page(wiki_id: str, path: str, content: str) -> dict[str, Any]:
    """Create or update a wiki page with Markdown content."""
    org_url, project, api_version = ado_base_parts()
    url = (
        f"{org_url}/{project}/_apis/wiki/wikis/{wiki_id}/pages"
        f"?path={quote(path)}&api-version={api_version}"
    )
    return request_json("PUT", url, json_body={"content": content})
