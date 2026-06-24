from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

from langgraph.graph import END
from langgraph.types import interrupt

from graph.copilot_client import run_copilot_prompt
from graph.formatters import (
    format_active_stories,
    format_agent_pools,
    format_build_status,
    format_created_release,
    format_created_work_item,
    format_diagnosis,
    format_iteration_capacities,
    format_pipeline_names,
    format_pool_agents,
    format_pm_capabilities,
    format_points_summary,
    format_team_points_summary,
    format_release_definitions,
    format_releases,
    format_run_agents,
    format_simple_list,
    format_subtasks,
    format_team_iterations,
    format_test_plans,
    format_test_run_results,
    format_test_runs,
    format_test_suites,
    format_trigger_pipeline,
    format_work_item_detail,
    format_work_item_query,
    format_update_work_item,
)
from graph.intent import extract_work_item_id, infer_intent
from state import ADOControllerState
from tools import (
    add_work_item_comment,
    assign_work_item,
    create_child_task,
    create_work_item,
    create_pull_request,
    create_release,
    diagnose_build_failure,
    get_iteration_capacities,
    get_release_details,
    get_work_item_detail,
    get_my_active_stories,
    get_pipeline_status,
    get_points_summary,
    get_story_subtasks,
    get_test_run_results,
    git_current_branch,
    git_diff_dev_head,
    link_work_items,
    list_area_paths,
    list_agents_used_by_run,
    list_agent_pools,
    list_iterations,
    list_pipeline_names,
    list_pool_agents,
    list_project_teams,
    list_team_members,
    list_release_definitions,
    list_releases,
    list_team_iterations,
    list_test_plans,
    list_test_runs,
    list_test_suites,
    list_work_item_types,
    search_work_items,
    set_work_item_tags,
    trigger_pipeline,
    update_work_item_fields,
    update_work_item_status,
)


def append_message(role: str, content: str) -> list[dict[str, Any]]:
    return [{"role": role, "content": content}]


def supervisor_router(state: ADOControllerState) -> ADOControllerState:
    user_input = state.get("user_input", "")
    intent = infer_intent(user_input)

    if intent == "CHAT":
        lowered = user_input.lower().strip()
        recent_messages = state.get("messages", []) if isinstance(state.get("messages"), list) else []
        recent_text = " ".join(
            str(m.get("content", "")).lower()
            for m in recent_messages[-8:]
            if isinstance(m, dict)
        )

        if lowered.startswith("for ") and any(
            token in recent_text
            for token in ["agent pool", "agent pools", "list pools", "list agents", "azure pipelines"]
        ):
            intent = "PIPELINES"

        # 'for [person]' after a points/stories query — treat as WORK_ITEMS
        if re.match(r"^for (the\s+)?[a-zA-Z]+(\s+[a-zA-Z]+){0,3}$", lowered) and any(
            token in recent_text
            for token in ["story point", "total story", "grand total", "points", "stories", "worked on"]
        ):
            intent = "WORK_ITEMS"

    return {
        "intent": intent,
        "messages": append_message("system", f"Routed request to category: {intent}"),
        "error": None,
    }


async def _extract_work_item_query_with_copilot(
    user_text: str,
    prior_result: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    prior_iteration = ""
    if isinstance(prior_result, dict) and prior_result.get("iteration_filter"):
        prior_iteration = str(prior_result.get("iteration_filter"))

    prompt = f"""
You are a strict JSON parameter extractor for Azure DevOps work-item queries.

Return ONLY a JSON object (no markdown, no prose) with exactly these keys:
- query_type: \"points\" | \"stories\" | \"none\"
- assigned_to_user: string | null
- assigned_to_me: boolean | null
- include_closed: boolean | null
- include_item_types: string[] | null
- iteration: string | null
- summary_only: boolean | null

Rules:
- If intent is unclear, set query_type to \"none\".
- Preserve person names in assigned_to_user when the request targets someone else.
- Use prior iteration when user says \"that sprint/iteration\" style follow-up.

Prior context iteration: {prior_iteration or "none"}
User input: {user_text}
""".strip()

    raw = await run_copilot_prompt(prompt)
    if not raw:
        return None

    candidate = raw.strip()
    match = re.search(r"\{.*\}", candidate, re.DOTALL)
    if match:
        candidate = match.group(0)

    try:
        data = json.loads(candidate)
    except Exception:
        return None

    if not isinstance(data, dict):
        return None

    query_type = str(data.get("query_type", "none")).lower()
    if query_type not in {"points", "stories", "none"}:
        query_type = "none"

    include_item_types = data.get("include_item_types")
    allowed_types = {"User Story", "Bug", "Task", "Issue", "Feature", "Epic"}
    if isinstance(include_item_types, list):
        include_item_types = [item for item in include_item_types if isinstance(item, str) and item in allowed_types]
        if not include_item_types:
            include_item_types = None
    else:
        include_item_types = None

    assigned_to_user = data.get("assigned_to_user")
    if not isinstance(assigned_to_user, str) or not assigned_to_user.strip():
        assigned_to_user = None
    else:
        assigned_to_user = assigned_to_user.strip()

    def _as_bool_or_none(value: Any) -> bool | None:
        return value if isinstance(value, bool) else None

    iteration = data.get("iteration")
    if not isinstance(iteration, str) or not iteration.strip():
        iteration = None
    else:
        iteration = iteration.strip()

    return {
        "query_type": query_type,
        "assigned_to_user": assigned_to_user,
        "assigned_to_me": _as_bool_or_none(data.get("assigned_to_me")),
        "include_closed": _as_bool_or_none(data.get("include_closed")),
        "include_item_types": include_item_types,
        "iteration": iteration,
        "summary_only": _as_bool_or_none(data.get("summary_only")),
    }


async def handle_chat_async(state: ADOControllerState) -> ADOControllerState:
    try:
        user_text = state.get("user_input", "")
        history = state.get("messages", [])

        recent_turns: list[str] = []
        for message in history[-8:]:
            if not isinstance(message, dict):
                continue
            role = str(message.get("role", "user")).lower()
            content = str(message.get("content", ""))
            if content:
                recent_turns.append(f"{role}: {content}")

        convo_context = "\n".join(recent_turns) if recent_turns else "No prior context."

        prompt = f"""
You are GitHub Copilot acting as a conversational assistant for an Azure DevOps automation app.
Answer the user's question naturally and concisely.

Capabilities you may mention when relevant:
- PR Creation: review local git diff, draft PR description, ask for approval, create ADO PR.
- Work Items: discover teams/sprints/types, query details, create/update/assign/comment/tag/link items.
- Pipelines: get build status, trigger builds, diagnose failures.

Do not claim actions were executed unless explicitly present in context.

Conversation context:
{convo_context}

Latest user message:
{user_text}
"""

        reply = await run_copilot_prompt(prompt)
        return {
            "messages": append_message("assistant", reply),
            "error": None,
        }
    except Exception as exc:
        return {
            "error": str(exc),
            "messages": append_message("system", f"Chat flow failed: {exc}"),
        }


def gather_context(state: ADOControllerState) -> ADOControllerState:
    try:
        branch = git_current_branch.invoke({})
        diff = git_diff_dev_head.invoke({})
        work_item_id = extract_work_item_id(branch)
        return {
            "current_branch": branch,
            "code_diff": diff,
            "work_item_id": work_item_id,
            "messages": append_message(
                "system",
                f"Collected branch={branch}, diff_length={len(diff)} chars, work_item_id={work_item_id}",
            ),
            "error": None,
        }
    except Exception as exc:
        return {
            "error": str(exc),
            "messages": append_message("system", f"Failed in gather_context: {exc}"),
        }


async def generate_description(state: ADOControllerState) -> ADOControllerState:
    if state.get("error"):
        return state

    branch = state.get("current_branch", "unknown")
    work_item_id = state.get("work_item_id")
    diff = state.get("code_diff", "")

    if not diff.strip():
        diff = "No diff found between dev...HEAD."

    prompt = f"""
You are a Principal Engineer writing an Azure DevOps pull request description.
Create a professional Markdown PR body with sections:
- Summary
- Technical Changes
- Risk and Rollback
- Validation Checklist
- Work Item Link

Constraints:
- Be concise and accurate to the diff.
- Do not invent files or behavior not present in the diff.
- If work item id exists, include 'AB#{work_item_id}' in Work Item Link.

Branch: {branch}
Work Item ID: {work_item_id}

Git Diff:
{diff[:20000]}
"""

    try:
        description = await run_copilot_prompt(prompt)
        return {
            "pr_title": f"{branch}: automated PR",
            "pr_description": description,
            "requires_approval": True,
            "messages": append_message("assistant", "PR description drafted and awaiting approval."),
            "error": None,
        }
    except Exception as exc:
        return {
            "error": str(exc),
            "messages": append_message("system", f"Failed in generate_description: {exc}"),
        }


def human_review(state: ADOControllerState) -> ADOControllerState:
    if state.get("error"):
        return state

    decision = interrupt(
        {
            "type": "pr_approval",
            "title": state.get("pr_title", "PR Draft"),
            "description": state.get("pr_description", ""),
        }
    )

    approved = bool(decision.get("approved", False)) if isinstance(decision, dict) else bool(decision)
    feedback = decision.get("feedback") if isinstance(decision, dict) else None

    return {
        "approved": approved,
        "review_feedback": feedback,
        "messages": append_message(
            "system",
            "PR approved by reviewer." if approved else "PR rejected by reviewer; awaiting revisions.",
        ),
        "error": None,
    }


def execute_ado_pr(state: ADOControllerState) -> ADOControllerState:
    if state.get("error"):
        return state

    if not state.get("approved", False):
        return {
            "messages": append_message("assistant", "PR creation aborted after review rejection."),
            "error": None,
        }

    try:
        result = create_pull_request.invoke(
            {
                "title": state.get("pr_title", "Automated PR"),
                "description": state.get("pr_description", ""),
                "source_branch": state.get("current_branch", ""),
                "target_branch": "dev",
                "work_item_id": state.get("work_item_id"),
            }
        )
        pr_url = result.get("url", "")
        return {
            "ado_result": result,
            "pr_url": pr_url,
            "messages": append_message("assistant", f"PR created successfully: {pr_url}"),
            "error": None,
        }
    except Exception as exc:
        return {
            "error": str(exc),
            "messages": append_message("system", f"Failed in execute_ado_pr: {exc}"),
        }


async def _reexecute_command(
    active_command: str,
    filters: dict[str, Any],
    state: ADOControllerState,
) -> ADOControllerState:
    """
    Re-run a previously executed analytical command using a (possibly merged) filter dict.
    Called exclusively by the context-merge path in handle_work_items.

    Supported commands: LIST_TEAM_POINTS | POINTS | STORIES | SEARCH
    Returns a partial state dict (messages, ado_result, error).
    """
    iteration: str | None = filters.get("iteration")
    assignee_name: str | None = filters.get("assignee_name")
    assigned_to_me: bool = bool(filters.get("assigned_to_me", True))
    include_closed: bool = bool(filters.get("include_closed", False))
    include_item_types: list[str] = filters.get("include_item_types") or ["User Story", "Bug", "Task"]
    scope_all_team: bool = bool(filters.get("scope_all_team", False))

    if active_command == "LIST_TEAM_POINTS":
        members_result = await asyncio.to_thread(list_team_members.invoke, {"team_name": None})
        members = [
            m for m in members_result.get("members", [])
            if isinstance(m, dict) and m.get("display_name")
        ]
        if not members:
            return {"messages": append_message("assistant", "Could not fetch team members."), "error": None}

        async def _pts(dn: str) -> dict[str, Any]:
            return await asyncio.to_thread(
                get_points_summary.invoke,
                {"iteration": iteration, "assigned_to_me": False, "assigned_to_user": dn,
                 "include_closed": include_closed, "include_item_types": include_item_types},
            )

        rows = list(await asyncio.gather(*[_pts(m["display_name"]) for m in members]))
        return {
            "ado_result": {"team_points": rows, "iteration": iteration},
            "messages": append_message("assistant", format_team_points_summary(rows, iteration)),
            "error": None,
        }

    if active_command == "POINTS":
        pts = await asyncio.to_thread(
            get_points_summary.invoke,
            {
                "iteration": iteration,
                "assigned_to_me": assigned_to_me and not assignee_name,
                "assigned_to_user": assignee_name,
                "include_closed": include_closed,
                "include_item_types": include_item_types,
            },
        )
        return {
            "ado_result": pts,
            "messages": append_message("assistant", format_points_summary(pts)),
            "error": None,
        }

    if active_command == "STORIES":
        res = await asyncio.to_thread(
            get_my_active_stories.invoke,
            {
                "assigned_to_me": assigned_to_me and not assignee_name,
                "assigned_to_user": assignee_name,
                "include_closed": include_closed,
                **({"iteration": iteration} if iteration else {}),
            },
        )
        return {
            "ado_result": res,
            "messages": append_message("assistant", format_active_stories(res)),
            "error": None,
        }

    # SEARCH or unknown — fall back to text search
    logger.warning("[_reexecute_command] unknown command %r — attempting search fallback", active_command)
    search_res = await asyncio.to_thread(
        search_work_items.invoke,
        {
            "iteration": iteration,
            "assigned_to_me": assigned_to_me,
            "include_closed": include_closed,
            "max_items": 200,
        },
    )
    return {
        "ado_result": search_res,
        "messages": append_message("assistant", format_work_item_query(search_res)),
        "error": None,
    }


async def handle_work_items(state: ADOControllerState) -> ADOControllerState:
    """Work-item handler.

    Mutation commands (create / update / assign / comment / tag / link / status)
    are handled deterministically via explicit regex — they contain work item IDs
    or unambiguous keywords.

    Analytical queries (points, stories, search) go through the Copilot SDK
    structured extractor so the LLM handles grammar, not regex.

    Context-merging: if the user sends a short follow-up that only overrides a
    filter (e.g. "only for 12.6 sprint"), the node detects this via
    `detect_filter_update`, merges into `state["current_filters"]`, and
    re-executes the `state["active_command"]` without requiring the user to
    repeat the full query.
    """
    from graph.extractor import detect_filter_update, extract_analytics_params

    text = state.get("user_input", "")

    try:
        lowered = text.lower()

        # ── 0. Context-merging: detect pure filter-update follow-ups ──────────────
        _active_cmd: str | None = state.get("active_command")
        _cur_filters: dict[str, Any] = state.get("current_filters") or {}

        if _active_cmd and _cur_filters:
            update = await detect_filter_update(text, _active_cmd, _cur_filters)
            if update.is_filter_update:
                logger.info(
                    "[handle_work_items] context-merge triggered for active_command=%r "
                    "with overrides: %s",
                    _active_cmd,
                    update.model_dump(exclude_none=True, exclude={"is_filter_update"}),
                )
                # Merge non-None override fields into current filters
                merged: dict[str, Any] = dict(_cur_filters)
                if update.iteration is not None:
                    merged["iteration"] = update.iteration
                if update.assignee_name is not None:
                    merged["assignee_name"] = update.assignee_name
                    merged["assigned_to_me"] = False
                if update.assigned_to_me is not None:
                    merged["assigned_to_me"] = update.assigned_to_me
                    if update.assigned_to_me:
                        merged["assignee_name"] = None
                if update.include_closed is not None:
                    merged["include_closed"] = update.include_closed
                if update.include_item_types is not None:
                    merged["include_item_types"] = update.include_item_types
                if update.scope_all_team is not None:
                    merged["scope_all_team"] = update.scope_all_team

                # Re-execute the stored command with merged filters
                result_state = await _reexecute_command(_active_cmd, merged, state)
                result_state["active_command"] = _active_cmd
                result_state["current_filters"] = merged
                return result_state

        # ── 1. Discovery / metadata commands (purely keyword, no params) ──────────
        if any(
            token in lowered
            for token in [
                "help", "what can i do", "what all can", "list all things",
                "all operations", "all commands", "capabilities",
            ]
        ):
            return {"messages": append_message("assistant", format_pm_capabilities()), "error": None}

        if any(token in lowered for token in ["list iterations", "list sprints", "show sprints", "show iterations"]):
            result = list_iterations.invoke({"depth": 10})
            items = [str(i.get("path")) for i in result.get("iterations", []) if isinstance(i, dict)]
            return {"ado_result": result, "messages": append_message("assistant", format_simple_list("Iterations", items)), "error": None}

        if any(token in lowered for token in ["list areas", "area paths", "show areas"]):
            result = list_area_paths.invoke({"depth": 10})
            items = [str(i.get("path")) for i in result.get("areas", []) if isinstance(i, dict)]
            return {"ado_result": result, "messages": append_message("assistant", format_simple_list("Area Paths", items)), "error": None}

        # Team members story points (per-person aggregation) — must check BEFORE plain team listing
        _is_team_points = (
            any(t in lowered for t in ["team member", "team members", "teammate", "teammates", "team mate", "team mates", "my team"])
            and any(t in lowered for t in ["point", "points", "story point", "story points"])
        )
        if _is_team_points:
            # Extract iteration from query
            _iter_m = re.search(r"(?:iteration|sprint)\s+([\d]+\.[\d]+[\w\.-]*)", lowered)
            _iter_bare = re.search(r"\b([\d]+\.[\d]+[\w\.-]*)\b", lowered)
            _team_iter = (_iter_m.group(1) if _iter_m else _iter_bare.group(1) if _iter_bare else None)
            # Fall back to prior context iteration
            if not _team_iter:
                _prior = state.get("ado_result")
                if isinstance(_prior, dict) and _prior.get("iteration_filter"):
                    _team_iter = str(_prior["iteration_filter"])
            _include_closed = any(t in lowered for t in ["include closed", "all states", "closed too"])
            _include_types = ["User Story", "Bug", "Task"]

            members_result = list_team_members.invoke({"team_name": None})
            members = [
                m for m in members_result.get("members", [])
                if isinstance(m, dict) and m.get("display_name")
            ]
            if not members:
                return {"messages": append_message("assistant", "Could not fetch team members. Check team configuration."), "error": None}

            async def _get_member_pts(display_name: str) -> dict[str, Any]:
                return await asyncio.to_thread(
                    get_points_summary.invoke,
                    {"iteration": _team_iter, "assigned_to_me": False, "assigned_to_user": display_name,
                     "include_closed": _include_closed, "include_item_types": _include_types},
                )

            member_points = await asyncio.gather(*[_get_member_pts(m["display_name"]) for m in members])
            result_list = list(member_points)
            _team_filters = {
                "iteration": _team_iter, "include_closed": _include_closed,
                "include_item_types": _include_types, "scope_all_team": True,
            }
            return {
                "ado_result": {"team_points": result_list, "iteration": _team_iter},
                "messages": append_message("assistant", format_team_points_summary(result_list, _team_iter)),
                "active_command": "LIST_TEAM_POINTS",
                "current_filters": _team_filters,
                "error": None,
            }

        # Plain team listing (no points context)
        if any(token in lowered for token in ["list teams", "show teams", "project teams", "list my team", "show my team"]):
            result = list_project_teams.invoke({})
            items = [str(i.get("name")) for i in result.get("teams", []) if isinstance(i, dict)]
            return {"ado_result": result, "messages": append_message("assistant", format_simple_list("Teams", items)), "error": None}

        # List team members (without points context)
        if any(token in lowered for token in ["list team members", "list me team members", "show team members", "team members", "list members"]):
            result = list_team_members.invoke({"team_name": None})
            members = result.get("members", [])
            if members:
                items = [f"{m.get('display_name')} ({m.get('unique_name')})" for m in members if isinstance(m, dict)]
                return {"ado_result": result, "messages": append_message("assistant", format_simple_list("Team Members", items)), "error": None}
            else:
                return {"ado_result": result, "messages": append_message("assistant", "No team members found."), "error": None}

        if any(token in lowered for token in ["work item types", "list types", "show types"]):
            result = list_work_item_types.invoke({})
            items = [str(i.get("name")) for i in result.get("types", []) if isinstance(i, dict)]
            return {"ado_result": result, "messages": append_message("assistant", format_simple_list("Work Item Types", items)), "error": None}

        # ── 2. Explicit mutation commands (deterministic — contain IDs / keywords) ─

        # Work item detail
        detail_match = re.search(r"(?:show|get|details?\s+for)\s+(?:work item\s+)?(\d{2,})", lowered)
        if detail_match:
            result = get_work_item_detail.invoke({"id": int(detail_match.group(1)), "expand_relations": True})
            return {"ado_result": result, "messages": append_message("assistant", format_work_item_detail(result)), "error": None}

        # Create child task
        create_child_match = re.search(r"create\s+(?:subtask|child task)\s+(?:for\s+)?(\d{2,})(?::|\s+)(.+)$", text, re.IGNORECASE)
        if create_child_match:
            result = create_child_task.invoke({"parent_id": int(create_child_match.group(1)), "title": create_child_match.group(2).strip().strip('"')})
            return {"ado_result": result, "messages": append_message("assistant", format_created_work_item(result)), "error": None}

        # Create work item
        create_match = re.search(r"create\s+(user story|bug|task|feature|epic|issue)(?:\s+for\s+(\d{2,}))?(?::|\s+)(.+)$", text, re.IGNORECASE)
        if create_match:
            result = create_work_item.invoke({
                "work_item_type": create_match.group(1).strip().title(),
                "title": create_match.group(3).strip().strip('"'),
                "parent_id": int(create_match.group(2)) if create_match.group(2) else None,
            })
            return {"ado_result": result, "messages": append_message("assistant", format_created_work_item(result)), "error": None}

        # Assign
        assign_match = re.search(r"assign\s+(\d{2,})\s+to\s+(.+)$", text, re.IGNORECASE)
        if assign_match:
            wid = int(assign_match.group(1))
            assignee = assign_match.group(2).strip().strip('"')
            result = assign_work_item.invoke({"id": wid, "assignee": assignee})
            return {"ado_result": result, "messages": append_message("assistant", f"Assigned work item #{wid} to {assignee}."), "error": None}

        # Comment
        comment_match = re.search(r"(?:add\s+comment\s+to|comment\s+on|comment)\s+(\d{2,})\s*[:\-]\s*(.+)$", text, re.IGNORECASE)
        if comment_match:
            wid = int(comment_match.group(1))
            result = add_work_item_comment.invoke({"id": wid, "comment": comment_match.group(2).strip()})
            return {"ado_result": result, "messages": append_message("assistant", f"Added comment to work item #{wid}."), "error": None}

        # Tags
        tag_match = re.search(r"(?:set|add)\s+tags?\s+(?:for\s+)?(\d{2,})\s*[:\-]?\s*(.+)$", text, re.IGNORECASE)
        if tag_match:
            wid = int(tag_match.group(1))
            tags = [p.strip() for p in re.split(r"[,;]", tag_match.group(2)) if p.strip()]
            mode = "replace" if "set tags" in lowered else "append"
            result = set_work_item_tags.invoke({"id": wid, "tags": tags, "mode": mode})
            return {"ado_result": result, "messages": append_message("assistant", f"Updated tags on work item #{wid}: {result.get('tags', '')}"), "error": None}

        # Link
        link_match = re.search(r"link\s+(\d{2,})\s+to\s+(\d{2,})(?:\s+as\s+(related|child|parent|blocks|blocked-by))?", lowered)
        if link_match:
            relation_map = {
                "related": "System.LinkTypes.Related",
                "child": "System.LinkTypes.Hierarchy-Forward",
                "parent": "System.LinkTypes.Hierarchy-Reverse",
                "blocks": "System.LinkTypes.Dependency-Forward",
                "blocked-by": "System.LinkTypes.Dependency-Reverse",
            }
            rel_token = link_match.group(3) or "related"
            result = link_work_items.invoke({
                "source_id": int(link_match.group(1)),
                "target_id": int(link_match.group(2)),
                "link_type": relation_map.get(rel_token, "System.LinkTypes.Related"),
            })
            return {"ado_result": result, "messages": append_message("assistant", f"Linked #{link_match.group(1)} to #{link_match.group(2)} as {rel_token}."), "error": None}

        # Update field
        update_field_match = re.search(r"update\s+(\d{2,})\s+([a-zA-Z0-9_.\- ]+)\s+to\s+(.+)$", text, re.IGNORECASE)
        if update_field_match:
            wid = int(update_field_match.group(1))
            field_name = update_field_match.group(2).strip()
            field_value = update_field_match.group(3).strip().strip('"')
            result = update_work_item_fields.invoke({"id": wid, "fields": {field_name: field_value}})
            return {"ado_result": result, "messages": append_message("assistant", f"Updated #{wid}: {field_name} -> {field_value}."), "error": None}

        # Status transition
        status_match = re.search(r"(\d{2,})\D+(new|active|resolved|closed|done|to do|in progress)", lowered)
        if status_match:
            wid = int(status_match.group(1))
            result = update_work_item_status.invoke({"id": wid, "status": status_match.group(2).title()})
            return {"ado_result": result, "messages": append_message("assistant", format_update_work_item(result)), "error": None}

        # Subtasks (needs IDs or prior context — still deterministic)
        if any(token in lowered for token in ["subtask", "subtasks"]) and "create" not in lowered:
            parent_ids = [int(v) for v in re.findall(r"\b\d{4,}\b", lowered)]
            if not parent_ids:
                prior_r = state.get("ado_result") or {}
                if isinstance(prior_r, dict):
                    for item in prior_r.get("work_items", []):
                        if isinstance(item, dict):
                            raw_id = item.get("id")
                            if isinstance(raw_id, int):
                                parent_ids.append(raw_id)
                            elif isinstance(raw_id, str) and raw_id.isdigit():
                                parent_ids.append(int(raw_id))
            if not parent_ids:
                return {"messages": append_message("assistant", "Please provide story IDs, or ask for stories first then request subtasks."), "error": None}
            include_all = not any(t in lowered for t in ["active only", "open only", "not closed"])
            result = get_story_subtasks.invoke({"parent_ids": parent_ids, "include_all_states": include_all})
            return {"ado_result": result, "messages": append_message("assistant", format_subtasks(result)), "error": None}

        # ── 3. Context-aware total follow-up (reuse cached result) ────────────────
        is_total_followup = re.match(
            r"^(need|show|give|what.?s?|get|tell me|what is)\s+(the\s+)?(total|grand total|sum|full total|overall)(\s+(story\s+)?points?)?\s*\.?\s*$",
            lowered.strip(),
        )
        if is_total_followup:
            maybe_prior = state.get("ado_result")
            if isinstance(maybe_prior, dict) and "total_story_points" in maybe_prior:
                return {"ado_result": maybe_prior, "messages": append_message("assistant", format_points_summary(maybe_prior, summary_only=True)), "error": None}

        # ── 4. Analytical queries — LLM extracts params, we execute deterministically
        is_analytical = any(
            token in lowered
            for token in [
                "point", "points", "story point", "story points",
                "story", "stories",
                "worked on", "worked-on", "i worked", "my completed", "my done",
                "show all", "list all", "all team", "whole team", "everyone's",
                "assigned to me", "my work", "my active",
            ]
        ) or re.match(r"^for\s+(the\s+)?[a-zA-Z]", lowered)

        if is_analytical:
            prior_ado = state.get("ado_result")
            prior_ado_dict = prior_ado if isinstance(prior_ado, dict) else None

            params = await extract_analytics_params(text, prior_ado_dict)

            # Inherit iteration + scope from current_filters when LLM returned nothing
            # (e.g. "list those stories" after a team-points query has no explicit iteration)
            if _cur_filters:
                if not params.iteration and _cur_filters.get("iteration"):
                    logger.info(
                        "[handle_work_items] inheriting iteration=%r from current_filters",
                        _cur_filters["iteration"],
                    )
                    params = params.model_copy(update={"iteration": _cur_filters["iteration"]})
                if not params.scope_all_team and _cur_filters.get("scope_all_team"):
                    logger.info("[handle_work_items] inheriting scope_all_team=True from current_filters")
                    params = params.model_copy(update={"scope_all_team": True, "assigned_to_me": False})
            if not params.iteration and any(t in lowered for t in ["last sprint", "last iteration", "previous sprint"]):
                try:
                    iter_result = list_iterations.invoke({"depth": 10})
                    versioned: list[tuple[int, int, str]] = []
                    for it in iter_result.get("iterations", []):
                        if not isinstance(it, dict):
                            continue
                        path = str(it.get("path", ""))
                        m = re.search(r"(\d+)\.(\d+)", path)
                        if m:
                            versioned.append((int(m.group(1)), int(m.group(2)), path))
                    if versioned:
                        versioned.sort()
                        chosen = versioned[-2] if len(versioned) >= 2 else versioned[-1]
                        nm = re.search(r"(\d+\.\d+)", chosen[2])
                        if nm:
                            params = params.model_copy(update={"iteration": nm.group(1)})
                except Exception:
                    pass

            query_type = params.query_type

            if query_type == "points":
                points_result = get_points_summary.invoke({
                    "iteration": params.iteration,
                    "assigned_to_me": params.assigned_to_me and not params.assignee_name,
                    "assigned_to_user": params.assignee_name or (None if params.assigned_to_me else None),
                    "include_closed": params.include_closed,
                    "include_item_types": params.include_item_types,
                })
                _pts_filters = {
                    "iteration": params.iteration,
                    "assignee_name": params.assignee_name,
                    "assigned_to_me": params.assigned_to_me,
                    "include_closed": params.include_closed,
                    "include_item_types": params.include_item_types,
                    "scope_all_team": params.scope_all_team,
                }
                return {
                    "ado_result": points_result,
                    "messages": append_message("assistant", format_points_summary(points_result, summary_only=params.summary_only)),
                    "active_command": "POINTS",
                    "current_filters": _pts_filters,
                    "error": None,
                }

            if query_type == "stories":
                _scope_all = params.scope_all_team
                result = get_my_active_stories.invoke({
                    "assigned_to_me": (params.assigned_to_me and not params.assignee_name) if not _scope_all else False,
                    "assigned_to_user": params.assignee_name or None,
                    "include_closed": params.include_closed,
                    **({"iteration": params.iteration} if params.iteration else {}),
                })
                _stories_filters = {
                    "iteration": params.iteration,
                    "assignee_name": params.assignee_name,
                    "assigned_to_me": params.assigned_to_me,
                    "include_closed": params.include_closed,
                    "include_item_types": params.include_item_types,
                    "scope_all_team": params.scope_all_team,
                }
                return {
                    "ado_result": result,
                    "messages": append_message("assistant", format_active_stories(result)),
                    "active_command": "STORIES",
                    "current_filters": _stories_filters,
                    "error": None,
                }

            # LLM returned "none" — attempt a broad search as last resort
            if any(token in lowered for token in ["search", "find", "list work items", "list bugs", "list tasks", "list features"]):
                type_match = re.search(r"\b(user story|bug|task|feature|epic|issue)s?\b", lowered)
                state_m = re.search(r"\b(active|new|resolved|closed|done|in progress|to do)\b", lowered)
                text_match = re.search(r"(?:with|containing)\s+(.+)$", text, re.IGNORECASE)
                search_result = search_work_items.invoke({
                    "text": text_match.group(1).strip() if text_match else None,
                    "work_item_type": type_match.group(1).title() if type_match else None,
                    "state": state_m.group(1).title() if state_m else None,
                    "iteration": params.iteration,
                    "assigned_to_me": params.assigned_to_me,
                    "include_closed": params.include_closed,
                    "max_items": 200,
                })
                _search_filters = {
                    "iteration": params.iteration,
                    "assigned_to_me": params.assigned_to_me,
                    "include_closed": params.include_closed,
                }
                return {
                    "ado_result": search_result,
                    "messages": append_message("assistant", format_work_item_query(search_result)),
                    "active_command": "SEARCH",
                    "current_filters": _search_filters,
                    "error": None,
                }

        return {
            "messages": append_message("assistant", "Work item command not recognized. Say 'help' to see the full PM operation catalog."),
            "error": None,
        }
    except Exception as exc:
        return {
            "error": str(exc),
            "messages": append_message("system", f"Work item flow failed: {exc}"),
        }


def handle_pipelines(state: ADOControllerState) -> ADOControllerState:
    text = state.get("user_input", "")

    try:
        lowered = text.lower()

        run_agents_match = re.search(r"(?:agents\s+used\s+by\s+(?:run|build)|run\s+agents|agents\s+for\s+run)\s+(\d+)", lowered)
        if run_agents_match:
            build_id = int(run_agents_match.group(1))
            result = list_agents_used_by_run.invoke({"build_id": build_id})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_run_agents(result)),
                "error": None,
            }

        if any(token in lowered for token in ["list release definitions", "release definitions", "show release definitions"]):
            result = list_release_definitions.invoke({"max_items": 200})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_release_definitions(result)),
                "error": None,
            }

        if any(token in lowered for token in ["list releases", "show releases"]):
            definition_match = re.search(r"definition\s+(\d+)", lowered)
            status_match = re.search(r"status\s+(active|abandoned|draft)", lowered)
            result = list_releases.invoke(
                {
                    "definition_id": int(definition_match.group(1)) if definition_match else None,
                    "status": status_match.group(1) if status_match else None,
                    "max_items": 100,
                }
            )
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_releases(result)),
                "error": None,
            }

        create_release_match = re.search(r"create\s+release\s+(?:for\s+)?(?:definition\s+)?(\d+)", lowered)
        if create_release_match:
            definition_id = int(create_release_match.group(1))
            result = create_release.invoke({"definition_id": definition_id})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_created_release(result)),
                "error": None,
            }

        release_detail_match = re.search(r"(?:release\s+details|show\s+release)\s+(\d+)", lowered)
        if release_detail_match:
            release_id = int(release_detail_match.group(1))
            result = get_release_details.invoke({"release_id": release_id})
            name = result.get("name", "(name unavailable)")
            status = result.get("status", "unknown")
            return {
                "ado_result": result,
                "messages": append_message("assistant", f"Release #{release_id}: {name} [status={status}]"),
                "error": None,
            }

        if any(token in lowered for token in ["list test plans", "show test plans"]):
            result = list_test_plans.invoke({"max_items": 200})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_test_plans(result)),
                "error": None,
            }

        suites_match = re.search(r"(?:list|show)\s+test\s+suites\s+(?:for\s+plan\s+)?(\d+)", lowered)
        if suites_match:
            plan_id = int(suites_match.group(1))
            result = list_test_suites.invoke({"plan_id": plan_id, "max_items": 500})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_test_suites(result)),
                "error": None,
            }

        if any(token in lowered for token in ["list test runs", "show test runs"]):
            result = list_test_runs.invoke({"max_items": 200})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_test_runs(result)),
                "error": None,
            }

        run_results_match = re.search(r"(?:test\s+run\s+results|results\s+for\s+run|show\s+run\s+results)\s+(\d+)", lowered)
        if run_results_match:
            run_id = int(run_results_match.group(1))
            result = get_test_run_results.invoke({"run_id": run_id, "max_items": 500})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_test_run_results(result)),
                "error": None,
            }

        if any(token in lowered for token in ["team iterations", "sprint list", "list team iterations", "list team sprints"]):
            timeframe_match = re.search(r"\b(current|future|past)\b", lowered)
            team_match = re.search(r"team\s+(.+)$", text, re.IGNORECASE)
            team_name = team_match.group(1).strip().strip('"') if team_match else None
            result = list_team_iterations.invoke(
                {
                    "team_name": team_name,
                    "timeframe": timeframe_match.group(1) if timeframe_match else "current",
                }
            )
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_team_iterations(result)),
                "error": None,
            }

        capacity_match = re.search(r"(?:capacity|capacities)\s+(?:for\s+iteration\s+)?([a-zA-Z0-9\-]+)(?:\s+team\s+(.+))?", text, re.IGNORECASE)
        if capacity_match and "pipeline" not in lowered and "build" not in lowered:
            iteration_id = capacity_match.group(1).strip()
            team_name = capacity_match.group(2).strip().strip('"') if capacity_match.group(2) else None
            result = get_iteration_capacities.invoke({"iteration_id": iteration_id, "team_name": team_name})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_iteration_capacities(result)),
                "error": None,
            }

        if any(token in lowered for token in ["list pools", "list agent pools", "show pools", "agent pools"]):
            result = list_agent_pools.invoke({"max_items": 500})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_agent_pools(result)),
                "error": None,
            }

        pool_agents_match = re.search(
            r"(?:list\s+agents\s+(?:in|for)\s+pool\s+|agents\s+(?:in|for)\s+|pool\s+)([A-Za-z0-9_.\- ]+)$",
            text,
            re.IGNORECASE,
        )
        if pool_agents_match and not re.search(r"\b(build|pipeline|run)\b", lowered):
            pool_name = pool_agents_match.group(1).strip().strip('"')
            if pool_name.lower() in {"pool", "pools"}:
                result = list_agent_pools.invoke({"max_items": 500})
                return {
                    "ado_result": result,
                    "messages": append_message("assistant", format_agent_pools(result)),
                    "error": None,
                }

            result = list_pool_agents.invoke({"pool_name": pool_name, "include_capabilities": False})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_pool_agents(result)),
                "error": None,
            }

        if lowered.strip() == "pool":
            prior_result = state.get("ado_result") if isinstance(state.get("ado_result"), dict) else {}
            if isinstance(prior_result, dict) and isinstance(prior_result.get("pool_name"), str):
                result = list_pool_agents.invoke({"pool_name": prior_result["pool_name"], "include_capabilities": False})
                return {
                    "ado_result": result,
                    "messages": append_message("assistant", format_pool_agents(result)),
                    "error": None,
                }

            return {
                "messages": append_message(
                    "assistant",
                    "Please provide a pool name, for example: 'list agents in pool GDAP_Deployment'.",
                ),
                "error": None,
            }

        if any(token in lowered for token in ["list all pipeline names", "list pipeline names", "pipeline names", "list pipelines", "show pipelines"]):
            result = list_pipeline_names.invoke({"max_items": 1000})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_pipeline_names(result)),
                "error": None,
            }

        status_match = re.search(r"build\s+(?:status\s+)?(\d+)", lowered)
        if status_match:
            build_id = int(status_match.group(1))
            result = get_pipeline_status.invoke({"build_id": build_id})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_build_status(result)),
                "error": None,
            }

        trigger_match = re.search(r"trigger\s+(?:pipeline|build)\s+(\d+)(?:\s+on\s+([\w\-/\.]+))?", lowered)
        if trigger_match:
            definition_id = int(trigger_match.group(1))
            branch = trigger_match.group(2) or "dev"
            result = trigger_pipeline.invoke({"definition_id": definition_id, "branch": branch})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_trigger_pipeline(result)),
                "error": None,
            }

        diagnose_match = re.search(r"diagnose\s+(?:build\s+)?(\d+)", lowered)
        if diagnose_match:
            build_id = int(diagnose_match.group(1))
            result = diagnose_build_failure.invoke({"build_id": build_id})
            return {
                "ado_result": result,
                "messages": append_message("assistant", format_diagnosis(result)),
                "error": None,
            }

        return {
            "messages": append_message(
                "assistant",
                "Pipeline command not recognized. Try: 'build status 123', 'agents used by run 123', 'list release definitions', 'list test plans', or 'list team iterations'.",
            ),
            "error": None,
        }
    except Exception as exc:
        return {
            "error": str(exc),
            "messages": append_message("system", f"Pipeline flow failed: {exc}"),
        }


def route_by_intent(state: ADOControllerState) -> str:
    intent = state.get("intent", "CHAT")
    if intent == "WORK_ITEMS":
        return "handle_work_items"
    if intent == "PIPELINES":
        return "handle_pipelines"
    if intent == "CHAT":
        return "handle_chat"
    return "gather_context"


def route_after_review(state: ADOControllerState) -> str:
    if state.get("approved", False):
        return "execute_ado_pr"
    return END
