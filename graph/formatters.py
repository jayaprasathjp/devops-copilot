from __future__ import annotations

from typing import Any


def format_pm_capabilities() -> str:
    return "\n".join(
        [
            "PM operations available:",
            "- Discovery: list iterations, list area paths, list teams, list work item types",
            "- Query: list stories, list points, search work items with filters",
            "- Details: show work item <id>",
            "- Create: create user story/bug/task/feature/epic",
            "- Update: update status/fields, assign item, set tags",
            "- Collaboration: add comment to work item",
            "- Traceability: link work items (related/child/parent/blocks)",
            "- Delivery: list agent pools/agents, agents used by run, list/create releases",
            "- Quality: list test plans/suites/runs, show test run results",
            "- Planning: list team iterations and iteration capacities",
            "Examples:",
            "- list iterations",
            "- search bugs in 12.6",
            "- show work item 12345",
            "- create user story \"Improve onboarding\"",
            "- assign 12345 to Jane Doe",
            "- add comment to 12345: Ready for UAT",
            "- link 12345 to 67890 as related",
            "- agents used by run 123",
            "- list release definitions",
            "- create release 42",
            "- list test plans",
            "- test run results 987",
            "- list team iterations",
            "- capacity for iteration <id>",
        ]
    )


def format_simple_list(title: str, items: list[str], max_items: int = 50) -> str:
    if not items:
        return f"{title}: none found."

    lines = [f"{title} ({len(items)}):"]
    for value in items[:max_items]:
        lines.append(f"- {value}")
    if len(items) > max_items:
        lines.append(f"- ...and {len(items) - max_items} more")
    return "\n".join(lines)


def format_work_item_detail(result: dict[str, Any]) -> str:
    fields = result.get("fields", {}) if isinstance(result.get("fields"), dict) else {}
    work_id = result.get("id", "?")
    title = fields.get("System.Title", "(title unavailable)")
    state = fields.get("System.State", "Unknown")
    item_type = fields.get("System.WorkItemType", "Unknown")
    assigned = fields.get("System.AssignedTo")
    if isinstance(assigned, dict):
        assigned = assigned.get("displayName")

    lines = [
        f"Work item #{work_id}: {title}",
        f"- Type: {item_type}",
        f"- State: {state}",
        f"- Assigned To: {assigned or 'Unassigned'}",
        f"- Iteration: {fields.get('System.IterationPath', 'n/a')}",
        f"- Area: {fields.get('System.AreaPath', 'n/a')}",
        f"- Tags: {fields.get('System.Tags', '') or 'none'}",
        f"- Relations: {result.get('relation_count', 0)}",
    ]
    return "\n".join(lines)


def format_created_work_item(result: dict[str, Any]) -> str:
    return (
        f"Created {result.get('work_item_type', 'work item')} #{result.get('id', '?')}: "
        f"{result.get('title', '(title unavailable)')}"
    )


def format_work_item_query(result: dict[str, Any]) -> str:
    items = result.get("work_items", [])
    count = int(result.get("count", 0))
    if not isinstance(items, list) or not items:
        return "No work items found for the requested filter."

    lines = [f"Found {count} work item(s):"]
    for item in items[:25]:
        lines.append(
            "- "
            f"#{item.get('id')}: {item.get('title') or '(title unavailable)'} "
            f"[{item.get('work_item_type')}/{item.get('state')}] "
            f"Assignee={item.get('assigned_to') or 'Unassigned'}"
        )
    if len(items) > 25:
        lines.append(f"- ...and {len(items) - 25} more")
    return "\n".join(lines)


def format_active_stories(result: dict[str, Any]) -> str:
    items = result.get("work_items", [])
    count = int(result.get("count", 0))
    iteration = result.get("iteration_filter")
    assigned_to_me = bool(result.get("assigned_to_me", True))

    scope = "assigned to you" if assigned_to_me else "in the project"
    header = f"Found {count} stor{'y' if count == 1 else 'ies'} {scope}"
    if iteration:
        header += f" in iteration {iteration}"
    header += "."

    if not items:
        return header

    lines = [header]
    for item in items[:25]:
        work_id = item.get("id", "?")
        title = item.get("title") or "(title unavailable)"
        state = item.get("state") or "Unknown"
        assignee = item.get("assigned_to") or "Unassigned"
        lines.append(f"- #{work_id}: {title} [{state}] — {assignee}")

    if len(items) > 25:
        lines.append(f"- ...and {len(items) - 25} more")

    return "\n".join(lines)


def format_update_work_item(result: dict[str, Any]) -> str:
    work_id = result.get("id", "?")
    fields = result.get("fields", {}) if isinstance(result.get("fields"), dict) else {}
    title = fields.get("System.Title", "(title unavailable)")
    state = fields.get("System.State", "Unknown")
    return f"Updated work item #{work_id}: {title} -> {state}."


def format_subtasks(result: dict[str, Any]) -> str:
    tasks = result.get("tasks", [])
    count = int(result.get("count", 0))
    parent_ids = result.get("parent_ids", [])
    all_states = bool(result.get("include_all_states", True))

    header = (
        f"Found {count} subtask{'s' if count != 1 else ''} "
        f"for stor{'ies' if len(parent_ids) != 1 else 'y'} {parent_ids} "
        f"({'all states' if all_states else 'open states only'})."
    )

    if not tasks:
        return header

    lines = [header, "Columns: Task ID | Parent Story | Title | State | Original | Completed | Remaining"]
    for task in tasks[:20]:
        lines.append(
            "- "
            f"{task.get('id')} | {task.get('parent_id')} | {task.get('title') or '(title unavailable)'} | "
            f"{task.get('state') or 'Unknown'} | {task.get('original_estimate')} | "
            f"{task.get('completed_work')} | {task.get('remaining_work')}"
        )

    if len(tasks) > 20:
        lines.append(f"- ...and {len(tasks) - 20} more")

    lines.append("All task fields are included in the backend payload.")
    return "\n".join(lines)


def format_build_status(result: dict[str, Any]) -> str:
    build_id = result.get("id", "?")
    definition = result.get("definition", {}) if isinstance(result.get("definition"), dict) else {}
    name = definition.get("name", "(pipeline)")
    status = result.get("status", "unknown")
    result_state = result.get("result", "n/a")
    branch = result.get("sourceBranch", "")
    return f"Build #{build_id} ({name}) status: {status}, result: {result_state}, branch: {branch}."


def format_trigger_pipeline(result: dict[str, Any]) -> str:
    build_id = result.get("id", "?")
    definition = result.get("definition", {}) if isinstance(result.get("definition"), dict) else {}
    name = definition.get("name", "(pipeline)")
    status = result.get("status", "unknown")
    branch = result.get("sourceBranch", "")
    return f"Triggered pipeline {name}. Build #{build_id} started with status {status} on {branch}."


def format_diagnosis(result: dict[str, Any]) -> str:
    build_id = result.get("build_id", "?")
    snippets = result.get("error_snippets", [])
    if not snippets:
        return f"No obvious error snippets were found in logs for build #{build_id}."

    lines = [f"Found error snippets in build #{build_id} logs:"]
    for snippet in snippets[:3]:
        log_id = snippet.get("log_id", "?")
        errors = snippet.get("error_lines", [])
        first = errors[0] if errors else "(no line captured)"
        lines.append(f"- Log {log_id}: {first}")

    if len(snippets) > 3:
        lines.append(f"- ...and {len(snippets) - 3} more logs with errors")

    return "\n".join(lines)


def format_points_summary(result: dict[str, Any], summary_only: bool = False) -> str:
    count = int(result.get("count", 0))
    total = float(result.get("total_story_points", 0.0))
    iteration = result.get("iteration_filter")
    assigned_to_me = bool(result.get("assigned_to_me", True))
    assigned_to_user: str | None = result.get("assigned_to_user")  # type: ignore[assignment]
    item_types = result.get("item_types", [])
    if assigned_to_user:
        scope = f"assigned to {assigned_to_user}"
    elif assigned_to_me:
        scope = "assigned to you"
    else:
        scope = "in the project"
    type_label = ", ".join(str(t) for t in item_types) if isinstance(item_types, list) else "selected types"

    # Grand total shown prominently first.
    grand_total_line = f"Grand Total Story Points: {total:g}"
    detail_line = f"Across {count} item(s) {scope}"
    if iteration:
        detail_line += f" in iteration {iteration}"
    detail_line += f" ({type_label})."

    if summary_only:
        return f"{grand_total_line}\n{detail_line}"

    items = result.get("items", [])
    if not isinstance(items, list) or not items:
        return f"{grand_total_line}\n{detail_line}"

    lines = [grand_total_line, detail_line, "", "Top items (showing first 15):"]
    for item in items[:15]:
        lines.append(
            "- "
            f"#{item.get('id')}: {item.get('title') or '(title unavailable)'} "
            f"[{item.get('work_item_type')}/{item.get('state')}] "
            f"Points={item.get('story_points', 0)}"
        )
    if len(items) > 15:
        lines.append(f"- ...and {len(items) - 15} more (total above includes all {count} items)")
    return "\n".join(lines)


def format_team_points_summary(results: list[dict[str, Any]], iteration: str | None) -> str:
    """Leaderboard of story points per team member."""
    iter_label = f" in sprint {iteration}" if iteration else ""
    lines = [f"Team Story Points{iter_label}:", ""]
    sorted_r = sorted(results, key=lambda r: float(r.get("total_story_points", 0)), reverse=True)
    grand_total = 0.0
    for r in sorted_r:
        name = r.get("assigned_to_user") or "Unknown"
        pts = float(r.get("total_story_points", 0))
        cnt = int(r.get("count", 0))
        grand_total += pts
        lines.append(f"- {name}: **{pts:g} pts** ({cnt} item(s))")
    lines += ["", f"**Grand Total: {grand_total:g} pts** across {len(sorted_r)} member(s)"]
    return "\n".join(lines)


def format_pipeline_names(result: dict[str, Any]) -> str:
    pipelines = result.get("pipelines", [])
    count = int(result.get("count", 0))
    if not isinstance(pipelines, list) or not pipelines:
        return "No pipelines found in this project."

    lines = [f"Found {count} pipeline(s):"]
    for pipe in pipelines[:50]:
        lines.append(f"- #{pipe.get('id')}: {pipe.get('name')} ({pipe.get('path') or '\\'})")
    if len(pipelines) > 50:
        lines.append(f"- ...and {len(pipelines) - 50} more")
    return "\n".join(lines)


def format_agent_pools(result: dict[str, Any]) -> str:
    pools = result.get("pools", [])
    if not isinstance(pools, list) or not pools:
        return "No Azure Pipelines agent pools were found."

    lines = [f"Found {len(pools)} agent pool(s):"]
    for pool in pools[:50]:
        lines.append(
            "- "
            f"#{pool.get('id')}: {pool.get('name')} "
            f"(hosted={pool.get('is_hosted')}, size={pool.get('size')})"
        )
    if len(pools) > 50:
        lines.append(f"- ...and {len(pools) - 50} more")
    return "\n".join(lines)


def format_pool_agents(result: dict[str, Any]) -> str:
    agents = result.get("agents", [])
    pool_name = result.get("pool_name") or result.get("pool_id")
    if not isinstance(agents, list) or not agents:
        return f"No agents found in pool {pool_name}."

    lines = [f"Found {len(agents)} agent(s) in pool {pool_name}:"]
    for agent in agents[:100]:
        lines.append(
            "- "
            f"#{agent.get('id')}: {agent.get('name')} "
            f"[status={agent.get('status')}, enabled={agent.get('enabled')}, os={agent.get('os_description')}, version={agent.get('version')}]"
        )
    if len(agents) > 100:
        lines.append(f"- ...and {len(agents) - 100} more")
    return "\n".join(lines)


def format_run_agents(result: dict[str, Any]) -> str:
    agents = result.get("agents", [])
    build_id = result.get("build_id", "?")
    if not isinstance(agents, list) or not agents:
        return f"No agent details were found for run {build_id}."

    lines = [f"Agents used by run {build_id} ({len(agents)}):"]
    for agent in agents[:50]:
        lines.append(
            "- "
            f"{agent.get('name')} [queue={agent.get('queue_name')}, result={agent.get('result')}]"
        )
    if len(agents) > 50:
        lines.append(f"- ...and {len(agents) - 50} more")
    return "\n".join(lines)


def format_release_definitions(result: dict[str, Any]) -> str:
    definitions = result.get("definitions", [])
    if not isinstance(definitions, list) or not definitions:
        return "No release definitions found."

    lines = [f"Found {len(definitions)} release definition(s):"]
    for definition in definitions[:50]:
        lines.append(f"- #{definition.get('id')}: {definition.get('name')} ({definition.get('path') or '/'})")
    if len(definitions) > 50:
        lines.append(f"- ...and {len(definitions) - 50} more")
    return "\n".join(lines)


def format_releases(result: dict[str, Any]) -> str:
    releases = result.get("releases", [])
    if not isinstance(releases, list) or not releases:
        return "No releases found for the selected filter."

    lines = [f"Found {len(releases)} release(s):"]
    for release in releases[:50]:
        lines.append(
            "- "
            f"#{release.get('id')}: {release.get('name')} [status={release.get('status')}, definition={release.get('definition')}]"
        )
    if len(releases) > 50:
        lines.append(f"- ...and {len(releases) - 50} more")
    return "\n".join(lines)


def format_created_release(result: dict[str, Any]) -> str:
    return f"Created release #{result.get('id', '?')}: {result.get('name', '(name unavailable)')}"


def format_test_plans(result: dict[str, Any]) -> str:
    plans = result.get("plans", [])
    if not isinstance(plans, list) or not plans:
        return "No test plans found."

    lines = [f"Found {len(plans)} test plan(s):"]
    for plan in plans[:50]:
        lines.append(f"- #{plan.get('id')}: {plan.get('name')} [state={plan.get('state')}]")
    if len(plans) > 50:
        lines.append(f"- ...and {len(plans) - 50} more")
    return "\n".join(lines)


def format_test_suites(result: dict[str, Any]) -> str:
    suites = result.get("suites", [])
    plan_id = result.get("plan_id", "?")
    if not isinstance(suites, list) or not suites:
        return f"No test suites found for plan {plan_id}."

    lines = [f"Found {len(suites)} suite(s) for plan {plan_id}:"]
    for suite in suites[:50]:
        lines.append(
            "- "
            f"#{suite.get('id')}: {suite.get('name')} [type={suite.get('suite_type')}, parent={suite.get('parent_suite')}]"
        )
    if len(suites) > 50:
        lines.append(f"- ...and {len(suites) - 50} more")
    return "\n".join(lines)


def format_test_runs(result: dict[str, Any]) -> str:
    runs = result.get("runs", [])
    if not isinstance(runs, list) or not runs:
        return "No test runs found."

    lines = [f"Found {len(runs)} test run(s):"]
    for run in runs[:50]:
        lines.append(
            "- "
            f"#{run.get('id')}: {run.get('name')} [state={run.get('state')}, outcome={run.get('outcome')}, total={run.get('total_tests')}]"
        )
    if len(runs) > 50:
        lines.append(f"- ...and {len(runs) - 50} more")
    return "\n".join(lines)


def format_test_run_results(result: dict[str, Any]) -> str:
    run_id = result.get("run_id", "?")
    summary = result.get("summary", {}) if isinstance(result.get("summary"), dict) else {}
    rows = result.get("results", [])
    header = (
        f"Run {run_id} results: total={result.get('count', 0)}, "
        f"passed={summary.get('passed', 0)}, failed={summary.get('failed', 0)}, "
        f"not_executed={summary.get('not_executed', 0)}"
    )
    if not isinstance(rows, list) or not rows:
        return header

    lines = [header]
    for row in rows[:30]:
        lines.append(f"- #{row.get('id')}: {row.get('test_case_title')} [{row.get('outcome')}/{row.get('state')}]")
    if len(rows) > 30:
        lines.append(f"- ...and {len(rows) - 30} more")
    return "\n".join(lines)


def format_team_iterations(result: dict[str, Any]) -> str:
    team = result.get("team", "")
    tf = result.get("timeframe", "")
    iters = result.get("iterations", [])
    if not isinstance(iters, list) or not iters:
        return f"No {tf} iterations found for team {team}."

    lines = [f"Team {team}: {len(iters)} {tf} iteration(s):"]
    for item in iters[:50]:
        lines.append(
            "- "
            f"{item.get('name')} [id={item.get('id')}, path={item.get('path')}, "
            f"start={item.get('start_date')}, finish={item.get('finish_date')}]"
        )
    if len(iters) > 50:
        lines.append(f"- ...and {len(iters) - 50} more")
    return "\n".join(lines)


def format_iteration_capacities(result: dict[str, Any]) -> str:
    team = result.get("team", "")
    iteration_id = result.get("iteration_id", "")
    capacities = result.get("capacities", [])
    if not isinstance(capacities, list) or not capacities:
        return f"No capacity rows found for team {team} iteration {iteration_id}."

    lines = [f"Capacity for team {team}, iteration {iteration_id} ({len(capacities)} member(s)):"]
    for member in capacities[:50]:
        activity_text = ", ".join(
            f"{a.get('name')}={a.get('capacity_per_day')}"
            for a in member.get("activities", [])
            if isinstance(a, dict)
        )
        lines.append(
            "- "
            f"{member.get('member')} [days_off={member.get('days_off_count')}] "
            f"activities: {activity_text or 'none'}"
        )
    if len(capacities) > 50:
        lines.append(f"- ...and {len(capacities) - 50} more")
    return "\n".join(lines)
