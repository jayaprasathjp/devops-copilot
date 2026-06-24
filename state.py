from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict


IntentCategory = Literal["PR_CREATION", "WORK_ITEMS", "PIPELINES", "CHAT"]


class ADOControllerState(TypedDict, total=False):
    # Accumulated chat history/state messages shared across nodes.
    messages: Annotated[list[dict[str, Any]], operator.add]

    # User input and routing metadata.
    user_input: str
    intent: IntentCategory
    thread_id: str

    # PR flow context.
    current_branch: str
    code_diff: str
    work_item_id: int | None
    pr_title: str
    pr_description: str
    pr_url: str

    # Human-in-the-loop review context.
    requires_approval: bool
    approved: bool
    review_feedback: str | None

    # Tool responses and error handling.
    ado_result: dict[str, Any]
    error: str | None

    # Conversational command memory — maintained across turns for context merging.
    # active_command: the last successfully executed operation class.
    #   Values: "LIST_TEAM_POINTS" | "POINTS" | "STORIES" | "SEARCH"
    # current_filters: the resolved parameter dict used in that execution.
    #   Keys mirror WorkItemAnalyticsParams fields plus "scope_all_team".
    active_command: str | None
    current_filters: dict[str, Any]
