"""Pydantic schemas for structured parameter extraction from natural-language work-item queries.

The LLM is forced to populate these models before any ADO REST call is made, eliminating
all regex-based parameter guessing.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ── Analytical query types ────────────────────────────────────────────────────

class WorkItemAnalyticsParams(BaseModel):
    """Parameters for points-summary and story-listing queries."""

    query_type: Literal["points", "stories", "none"] = Field(
        description="'points' = story-point totals; 'stories' = list work items; 'none' = unclear."
    )
    assignee_name: str | None = Field(
        default=None,
        description=(
            "Name of the specific person to query (e.g. 'Praveen', 'Praveen Balaji'). "
            "Null if the query is for the current user or all team members."
        ),
    )
    assigned_to_me: bool = Field(
        default=True,
        description="True if the query is for the currently authenticated user.",
    )
    iteration: str | None = Field(
        default=None,
        description=(
            "Sprint or iteration identifier exactly as stated, e.g. '12.6', '12.5.1'. "
            "Null if no specific iteration is mentioned."
        ),
    )
    include_closed: bool = Field(
        default=False,
        description="True if closed/done/removed items should be included.",
    )
    include_item_types: list[str] = Field(
        default_factory=lambda: ["User Story"],
        description=(
            "Work item types to include. Allowed values: "
            "'User Story', 'Bug', 'Task', 'Feature', 'Epic', 'Issue'. "
            "Default to ['User Story'] unless the query explicitly mentions bugs, tasks, etc."
        ),
    )
    summary_only: bool = Field(
        default=False,
        description="True if the user only wants the grand total, not the item list.",
    )
    scope_all_team: bool = Field(
        default=False,
        description="True if the user wants results for everyone, not just a specific person.",
    )


# ── Mutation / action schemas ─────────────────────────────────────────────────

class CreateWorkItemParams(BaseModel):
    work_item_type: str = Field(description="Type: User Story, Bug, Task, Feature, Epic, Issue.")
    title: str = Field(description="Title of the work item.")
    description: str | None = Field(default=None, description="Optional description.")
    assigned_to: str | None = Field(default=None)
    iteration_path: str | None = Field(default=None)
    story_points: float | None = Field(default=None)
    parent_id: int | None = Field(default=None, description="Parent work item ID for child linking.")


class UpdateWorkItemParams(BaseModel):
    work_item_id: int = Field(description="Numeric ID of the work item to update.")
    field_name: str = Field(description="Field to update, e.g. 'state', 'title', 'assigned_to'.")
    field_value: str = Field(description="New value for the field.")


class StatusUpdateParams(BaseModel):
    work_item_id: int
    new_status: str = Field(description="Target state: Active, Closed, Resolved, New, Done, In Progress, To Do.")


class SearchWorkItemsParams(BaseModel):
    text: str | None = Field(default=None, description="Title keyword search.")
    work_item_type: str | None = None
    state: str | None = None
    iteration: str | None = None
    assigned_to_me: bool = False
    include_closed: bool = True


# ── Context-merging follow-up detection ──────────────────────────────────────

class FilterUpdateParams(BaseModel):
    """
    Result of analysing whether a follow-up user message is a partial filter
    refinement rather than a new top-level command.

    When `is_filter_update=True` the caller should merge the non-None fields
    into `state["current_filters"]` and re-execute `state["active_command"]`.
    """

    is_filter_update: bool = Field(
        default=False,
        description=(
            "True when the message lacks a primary action verb (list/show/get/search/create) "
            "and is purely refining a prior query with a new iteration, assignee, or flag."
        ),
    )
    iteration: str | None = Field(
        default=None,
        description="Updated sprint/iteration id extracted from the message, e.g. '12.6'.",
    )
    assignee_name: str | None = Field(
        default=None,
        description="Updated assignee name. Null if not changing the assignee.",
    )
    assigned_to_me: bool | None = Field(
        default=None,
        description="True/False if the user is changing the scope to themselves. Null = no change.",
    )
    include_closed: bool | None = Field(
        default=None,
        description="True/False if the user is changing the closed-item inclusion. Null = no change.",
    )
    include_item_types: list[str] | None = Field(
        default=None,
        description="Updated item-type list. Null = no change.",
    )
    scope_all_team: bool | None = Field(
        default=None,
        description="True if the user is expanding scope to the whole team. Null = no change.",
    )
