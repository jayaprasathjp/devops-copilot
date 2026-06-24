from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from core.ado_client import ado_base_parts, request_json


@tool
def list_service_hook_subscriptions(max_items: int = 200) -> dict[str, Any]:
    """List Service Hooks subscriptions in the organization."""
    org_url, _, _ = ado_base_parts()
    url = f"{org_url}/_apis/hooks/subscriptions?api-version=7.1-preview.1"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {
            "id": s.get("id"),
            "event_type": s.get("eventType"),
            "consumer_id": s.get("consumerId"),
            "consumer_action_id": s.get("consumerActionId"),
            "status": s.get("status"),
        }
        for s in values[: max(1, min(max_items, 1000))]
        if isinstance(s, dict)
    ]
    return {"count": len(items), "subscriptions": items}


@tool
def get_service_hook_subscription(subscription_id: str) -> dict[str, Any]:
    """Get a single Service Hooks subscription by id."""
    org_url, _, _ = ado_base_parts()
    url = f"{org_url}/_apis/hooks/subscriptions/{subscription_id}?api-version=7.1-preview.1"
    return request_json("GET", url)


@tool
def list_service_hook_consumers() -> dict[str, Any]:
    """List available Service Hooks consumers (integration targets)."""
    org_url, _, _ = ado_base_parts()
    url = f"{org_url}/_apis/hooks/consumers?api-version=7.1-preview.1"
    data = request_json("GET", url)
    values = data.get("value", []) if isinstance(data.get("value"), list) else []
    items = [
        {"id": c.get("id"), "name": c.get("name"), "description": c.get("description")}
        for c in values
        if isinstance(c, dict)
    ]
    return {"count": len(items), "consumers": items}


@tool
def delete_service_hook_subscription(subscription_id: str) -> dict[str, Any]:
    """Delete a Service Hooks subscription by id."""
    org_url, _, _ = ado_base_parts()
    url = f"{org_url}/_apis/hooks/subscriptions/{subscription_id}?api-version=7.1-preview.1"
    request_json("DELETE", url)
    return {"deleted": True, "subscription_id": subscription_id}
