from __future__ import annotations

import re
from typing import Literal


def extract_work_item_id(branch: str) -> int | None:
    match = re.search(r"(\d{2,})", branch)
    return int(match.group(1)) if match else None


def infer_intent(text: str) -> Literal["PR_CREATION", "WORK_ITEMS", "PIPELINES", "CHAT"]:
    lowered = text.lower()

    # Use word-boundary checks so words like "which" do not trigger "hi" greeting routing.
    if re.search(r"\b(hi|hello|hey)\b", lowered) or any(
        phrase in lowered for phrase in ["good morning", "good afternoon", "how are you"]
    ):
        return "CHAT"

    if any(
        token in lowered
        for token in [
            "pipeline",
            "build",
            "trigger build",
            "build status",
            "logs",
            "pipeline names",
            "list pipelines",
            "agent pool",
            "agent pools",
            "list pools",
            "pool",
            "agents in",
            "list agents",
            "deployment pool",
            "release",
            "releases",
            "release definition",
            "test plan",
            "test plans",
            "test suite",
            "test run",
            "run results",
            "team iterations",
            "team sprints",
            "capacity",
            "capacities",
        ]
    ):
        return "PIPELINES"

    if any(
        token in lowered
        for token in [
            "story",
            "stories",
            "work item",
            "wit",
            "assigned to me",
            "status",
            "subtask",
            "subtasks",
            "task",
            "not only assigned",
            "not just mine",
            "not just my",
            "show all",
            "list all",
            "all not",
            "everyone's",
            "whole team",
            "all team",
            "point",
            "points",
            "story point",
            "story points",
            "sum of",
            "total sum",
            "worked on",
            "worked-on",
            "velocity",
            "iteration",
            "sprint",
            "area path",
            "areas",
            "work item type",
            "types",
            "assign",
            "comment",
            "tag",
            "link",
            "create bug",
            "create task",
            "create user story",
            "search work",
            "find work",
            "list work items",
            "teammate",
            "teammates",
            "team mate",
            "team mates",
            "my team",
            "team member",
            "team members",
            "list members",
            "list team members",
            "show team members",
            "help",
            "capabilities",
            "all operations",
        ]
    ):
        return "WORK_ITEMS"

    if any(
        token in lowered
        for token in [
            "pull request",
            "pr ",
            "create pr",
            "draft pr",
            "review my changes",
            "git diff",
            "open pr",
        ]
    ):
        return "PR_CREATION"

    return "CHAT"
