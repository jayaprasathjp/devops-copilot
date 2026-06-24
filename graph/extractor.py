"""Copilot-SDK-based structured parameter extractor.

Uses the Copilot LLM to fill a Pydantic model from a natural-language work-item
query instead of brittle regex matching.  The LLM understands grammar; we own
execution.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from graph.copilot_client import run_copilot_prompt
from graph.schemas import FilterUpdateParams, WorkItemAnalyticsParams

logger = logging.getLogger(__name__)


_ANALYTICS_PROMPT_TEMPLATE = """
You are a strict JSON parameter extractor for Azure DevOps work-item analytics.

Return ONLY a JSON object — no markdown fences, no prose — with exactly these keys:

{{
  "query_type": "<points | stories | none>",
  "assignee_name": "<person name or null>",
  "assigned_to_me": <true | false>,
  "iteration": "<sprint id like 12.6, or null>",
  "include_closed": <true | false>,
  "include_item_types": ["User Story"],
  "summary_only": <true | false>,
  "scope_all_team": <true | false>
}}

Rules:
- query_type = "points" when the user asks for story points, totals, or scores.
- query_type = "stories" when the user asks to list or see work items / user stories.
- query_type = "none" when intent is unclear.
- assignee_name: extract just the person's name, strip words like "total", "points", "sprint", "story".
  If the user says "my points" or "for me", set assignee_name=null and assigned_to_me=true.
- assigned_to_me: true when user says "my", "me", "I", "myself".
- scope_all_team: true when user says "all team", "everyone", "whole team", "not just mine".
- include_closed: true when user says "include closed", "worked on", "all states", "done items".
- summary_only: true when user says "total", "grand total", "just the number", "how many points".
- include_item_types: default ["User Story"]. Add "Bug" if bugs mentioned, "Task" if tasks, etc.
- For iteration: extract ONLY the numeric part (e.g. "12.6"). If user says "this sprint 12.6", return "12.6".
  If no sprint is specified, return null.

Prior context (use if user says "that sprint" / "same iteration" / "for me" as follow-up):
{prior_context}

User input: {user_input}
""".strip()


async def extract_analytics_params(
    user_text: str,
    prior_ado_result: dict[str, Any] | None = None,
) -> WorkItemAnalyticsParams:
    """
    Use the Copilot LLM to extract structured analytics parameters from a natural-language query.

    Falls back to a safe default (assigned_to_me=True, query_type='none') if parsing fails.
    """
    prior_iteration = ""
    prior_types: list[str] = []
    prior_include_closed = False

    if isinstance(prior_ado_result, dict):
        # Support both 'iteration_filter' (points/stories result) and 'iteration' (team_points result)
        prior_iteration = (
            str(prior_ado_result["iteration_filter"])
            if prior_ado_result.get("iteration_filter")
            else str(prior_ado_result["iteration"])
            if prior_ado_result.get("iteration")
            else ""
        )
        raw_types = prior_ado_result.get("item_types")
        if isinstance(raw_types, list):
            prior_types = [str(t) for t in raw_types]
        prior_include_closed = bool(prior_ado_result.get("include_closed", False))

    prior_context_lines = []
    if prior_iteration:
        prior_context_lines.append(f"- Last queried iteration: {prior_iteration}")
    if prior_types:
        prior_context_lines.append(f"- Last item types: {', '.join(prior_types)}")
    if prior_include_closed:
        prior_context_lines.append("- Last query included closed items")
    prior_context = "\n".join(prior_context_lines) if prior_context_lines else "none"

    prompt = _ANALYTICS_PROMPT_TEMPLATE.format(
        prior_context=prior_context,
        user_input=user_text,
    )

    try:
        raw = await run_copilot_prompt(prompt)
    except Exception:
        return WorkItemAnalyticsParams(query_type="none")

    # Extract JSON object from response (strips accidental markdown fences)
    candidate = raw.strip()
    json_match = re.search(r"\{.*\}", candidate, re.DOTALL)
    if json_match:
        candidate = json_match.group(0)

    try:
        data = json.loads(candidate)
    except Exception:
        return WorkItemAnalyticsParams(query_type="none")

    if not isinstance(data, dict):
        return WorkItemAnalyticsParams(query_type="none")

    # Sanitize allowed work item types
    _ALLOWED_TYPES = {"User Story", "Bug", "Task", "Feature", "Epic", "Issue"}
    raw_types_extracted = data.get("include_item_types")
    safe_types: list[str] = (
        [t for t in raw_types_extracted if isinstance(t, str) and t in _ALLOWED_TYPES]
        if isinstance(raw_types_extracted, list)
        else []
    )
    if not safe_types:
        # Inherit from prior context if available, else default
        safe_types = prior_types if prior_types else ["User Story"]

    # Resolve iteration: prefer extracted, then inherit from prior
    iteration = data.get("iteration")
    if not isinstance(iteration, str) or not iteration.strip():
        iteration = prior_iteration or None
    else:
        iteration = iteration.strip()

    # Sanitize assignee name — strip query noise words
    _NOISE = {
        "total", "story", "points", "point", "sprint", "iteration", "all",
        "grand", "sum", "for", "in", "of", "the", "this", "that", "include",
        "closed", "active", "assigned", "show", "get", "what", "my", "me",
    }
    assignee_raw = data.get("assignee_name")
    assignee_name: str | None = None
    if isinstance(assignee_raw, str) and assignee_raw.strip():
        tokens = [t for t in assignee_raw.strip().split() if t.lower() not in _NOISE]
        assignee_name = " ".join(tokens) if tokens else None

    def _bool(key: str, default: bool = False) -> bool:
        v = data.get(key)
        return bool(v) if isinstance(v, bool) else default

    query_type = str(data.get("query_type", "none")).lower()
    if query_type not in {"points", "stories", "none"}:
        query_type = "none"

    return WorkItemAnalyticsParams(
        query_type=query_type,  # type: ignore[arg-type]
        assignee_name=assignee_name,
        assigned_to_me=_bool("assigned_to_me", default=True) if not assignee_name else False,
        iteration=iteration,
        include_closed=_bool("include_closed"),
        include_item_types=safe_types,
        summary_only=_bool("summary_only"),
        scope_all_team=_bool("scope_all_team"),
    )


# ── Action verbs that signal a fresh top-level command ────────────────────────
_ACTION_VERBS = frozenset({
    "list", "show", "get", "find", "search", "create", "update", "assign",
    "add", "link", "comment", "trigger", "cancel", "retry", "close", "resolve",
    "open", "delete", "remove", "set", "run", "fetch", "display",
})

_FILTER_UPDATE_PROMPT = """
You are a strict JSON parameter extractor for an Azure DevOps assistant.

The user previously ran this operation: {active_command}
With these filters: {current_filters}

Now the user sent a short follow-up message. Decide:
- Is this message purely refining/overriding a single filter (iteration, assignee, include_closed, item types)?
- Or is it a brand-new top-level command?

Return ONLY a JSON object with exactly these keys:
{{
  "is_filter_update": <true | false>,
  "iteration": "<sprint id like 12.6, or null>",
  "assignee_name": "<person name or null>",
  "assigned_to_me": <true | false | null>,
  "include_closed": <true | false | null>,
  "include_item_types": ["User Story"] or null,
  "scope_all_team": <true | false | null>
}}

Rules:
- is_filter_update=true ONLY when the message has NO primary action verb (list/show/get/search/create/update/assign/find)
  and it is clearly overriding one parameter from the previous query.
- If the message contains an action verb directing a genuinely new operation, set is_filter_update=false.
- For null fields: use null when there is no change to that filter.
- For iteration: extract ONLY the numeric part, e.g. "12.6". Null if no sprint mentioned.
- For assignee_name: strip noise words (total, points, sprint, story, for, in, the, only).

User message: {user_input}
""".strip()


async def detect_filter_update(
    user_text: str,
    active_command: str,
    current_filters: dict[str, Any],
) -> FilterUpdateParams:
    """
    Determine whether *user_text* is a partial filter refinement for the prior
    *active_command*, or a fresh top-level request.

    Strategy:
      1. Fast-path: if the message contains a primary action verb → not a filter update.
      2. Fast-path: if the message contains only a bare sprint number and nothing else
         → definitely a filter update (override iteration).
      3. Otherwise: ask the Copilot LLM to classify and extract.

    Returns a FilterUpdateParams.  On any failure, returns is_filter_update=False
    so the caller falls through to normal command handling.
    """
    lowered = user_text.strip().lower()
    word_count = len(lowered.split())

    # ── Fast reject: explicit action verb present ─────────────────────────────
    if any(w in _ACTION_VERBS for w in lowered.split()):
        logger.debug("[filter_update] fast-reject: action verb found in %r", user_text)
        return FilterUpdateParams(is_filter_update=False)

    # ── Fast accept: bare sprint number only ──────────────────────────────────
    bare_sprint = re.fullmatch(r"[\w\s]*([\d]+\.[\d]+[\w\.-]*)[\w\s]*", lowered)
    if bare_sprint and word_count <= 6:
        iter_val = re.search(r"([\d]+\.[\d]+[\w\.-]*)", lowered)
        if iter_val:
            logger.info(
                "[filter_update] fast-accept bare sprint override: %r → iteration=%s",
                user_text, iter_val.group(1),
            )
            return FilterUpdateParams(is_filter_update=True, iteration=iter_val.group(1))

    # ── LLM-based classification for ambiguous short messages ─────────────────
    if word_count > 15:
        # Long messages are almost certainly new commands — skip LLM call.
        logger.debug("[filter_update] fast-reject: message too long (%d words)", word_count)
        return FilterUpdateParams(is_filter_update=False)

    prompt = _FILTER_UPDATE_PROMPT.format(
        active_command=active_command,
        current_filters=json.dumps(current_filters, default=str),
        user_input=user_text,
    )

    try:
        raw = await run_copilot_prompt(prompt)
    except Exception as exc:
        logger.warning("[filter_update] LLM call failed (%s); falling back to normal routing", exc)
        return FilterUpdateParams(is_filter_update=False)

    candidate = raw.strip()
    json_match = re.search(r"\{.*\}", candidate, re.DOTALL)
    if json_match:
        candidate = json_match.group(0)

    try:
        data = json.loads(candidate)
    except Exception:
        logger.warning("[filter_update] JSON parse error on LLM response; falling back")
        return FilterUpdateParams(is_filter_update=False)

    if not isinstance(data, dict):
        return FilterUpdateParams(is_filter_update=False)

    is_update = bool(data.get("is_filter_update", False))

    # Sanitize iteration
    raw_iter = data.get("iteration")
    iteration = raw_iter.strip() if isinstance(raw_iter, str) and raw_iter.strip() else None

    # Sanitize assignee
    _NOISE = {
        "total", "story", "points", "point", "sprint", "iteration", "only",
        "for", "in", "of", "the", "this", "that", "just", "please",
    }
    raw_assignee = data.get("assignee_name")
    assignee_name: str | None = None
    if isinstance(raw_assignee, str) and raw_assignee.strip():
        tokens = [t for t in raw_assignee.strip().split() if t.lower() not in _NOISE]
        assignee_name = " ".join(tokens) if tokens else None

    def _opt_bool(key: str) -> bool | None:
        v = data.get(key)
        return bool(v) if isinstance(v, bool) else None

    _ALLOWED_TYPES = {"User Story", "Bug", "Task", "Feature", "Epic", "Issue"}
    raw_types = data.get("include_item_types")
    item_types: list[str] | None = None
    if isinstance(raw_types, list):
        filtered = [t for t in raw_types if isinstance(t, str) and t in _ALLOWED_TYPES]
        item_types = filtered if filtered else None

    result = FilterUpdateParams(
        is_filter_update=is_update,
        iteration=iteration,
        assignee_name=assignee_name,
        assigned_to_me=_opt_bool("assigned_to_me"),
        include_closed=_opt_bool("include_closed"),
        include_item_types=item_types,
        scope_all_team=_opt_bool("scope_all_team"),
    )
    logger.info("[filter_update] LLM result for %r: %s", user_text, result.model_dump(exclude_none=True))
    return result
