from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from graph.copilot_client import run_copilot_prompt as _run_copilot_prompt
from graph.nodes import (
    execute_ado_pr,
    gather_context,
    generate_description,
    handle_chat_async,
    handle_pipelines,
    handle_work_items,
    human_review,
    route_after_review,
    route_by_intent,
    supervisor_router,
)
from state import ADOControllerState


__all__ = ["_run_copilot_prompt", "app_graph", "build_graph"]


def build_graph() -> Any:
    workflow = StateGraph(ADOControllerState)

    workflow.add_node("supervisor_router", supervisor_router)
    workflow.add_node("gather_context", gather_context)
    workflow.add_node("generate_description", generate_description)
    workflow.add_node("human_review", human_review)
    workflow.add_node("execute_ado_pr", execute_ado_pr)
    workflow.add_node("handle_work_items", handle_work_items)
    workflow.add_node("handle_pipelines", handle_pipelines)
    workflow.add_node("handle_chat", handle_chat_async)

    workflow.add_edge(START, "supervisor_router")

    workflow.add_conditional_edges(
        "supervisor_router",
        route_by_intent,
        {
            "gather_context": "gather_context",
            "handle_work_items": "handle_work_items",
            "handle_pipelines": "handle_pipelines",
            "handle_chat": "handle_chat",
        },
    )

    workflow.add_edge("gather_context", "generate_description")
    workflow.add_edge("generate_description", "human_review")

    workflow.add_conditional_edges(
        "human_review",
        route_after_review,
        {
            "execute_ado_pr": "execute_ado_pr",
            END: END,
        },
    )

    workflow.add_edge("execute_ado_pr", END)
    workflow.add_edge("handle_work_items", END)
    workflow.add_edge("handle_pipelines", END)
    workflow.add_edge("handle_chat", END)

    return workflow.compile(checkpointer=MemorySaver())


app_graph = build_graph()
