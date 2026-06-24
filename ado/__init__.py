"""Azure DevOps REST client tools, grouped by product area.

Each submodule exposes LangChain ``@tool`` callables that wrap a cohesive slice
of the Azure DevOps REST surface (Boards, Repos/Git, Pipelines, Releases, Test,
Wiki, Dashboards, Artifacts, Service Hooks).
"""

from core.ado_client import ADOAPIError

from ado.core import (
    get_project,
    list_project_processes,
    list_projects,
)
from ado.git_local import git_current_branch, git_diff_dev_head
from ado.pull_requests import create_pull_request
from ado.repos import (
    abandon_pull_request,
    add_pull_request_comment,
    add_pull_request_reviewer,
    complete_pull_request,
    create_branch,
    get_pull_request,
    list_branch_policies,
    list_branches,
    list_commits,
    list_pull_requests,
    list_repositories,
    set_pull_request_vote,
)
from ado.work_items import (
    add_work_item_comment,
    assign_work_item,
    create_child_task,
    create_work_item,
    delete_work_item,
    get_work_item_detail,
    get_work_items_batch,
    link_work_items,
    list_area_paths,
    list_iterations,
    list_project_teams,
    list_work_item_comments,
    list_work_item_types,
    run_wiql_query,
    search_work_items,
    set_work_item_tags,
    update_work_item_fields,
)
from ado.agile import (
    get_my_active_stories,
    get_points_summary,
    get_story_subtasks,
    update_work_item_status,
)
from ado.pipelines import (
    cancel_build,
    diagnose_build_failure,
    get_build_changes,
    get_build_definition,
    get_pipeline_status,
    list_agent_pools,
    list_agents_used_by_run,
    list_build_artifacts,
    list_builds,
    list_pipeline_names,
    list_pool_agents,
    retry_build,
    trigger_pipeline,
)
from ado.releases import (
    create_release,
    get_release_definition,
    get_release_details,
    list_release_approvals,
    list_release_definitions,
    list_releases,
    update_release_approval,
    update_release_environment,
)
from ado.test_plans import (
    get_test_run_results,
    list_test_cases,
    list_test_plans,
    list_test_runs,
    list_test_suites,
)
from ado.teams import (
    get_iteration_capacities,
    list_team_iterations,
    list_team_members,
)
from ado.wiki import (
    create_or_update_wiki_page,
    get_wiki_page,
    list_wiki_pages,
    list_wikis,
)
from ado.dashboards import get_dashboard_widgets, list_dashboards
from ado.artifacts import list_feed_packages, list_feeds, list_package_versions
from ado.service_hooks import (
    delete_service_hook_subscription,
    get_service_hook_subscription,
    list_service_hook_consumers,
    list_service_hook_subscriptions,
)


ALL_TOOLS = [
    # Core / projects
    list_projects,
    get_project,
    list_project_processes,
    # Local git
    git_current_branch,
    git_diff_dev_head,
    # Boards / work items
    list_iterations,
    list_area_paths,
    list_project_teams,
    list_work_item_types,
    get_work_item_detail,
    search_work_items,
    create_work_item,
    update_work_item_fields,
    assign_work_item,
    add_work_item_comment,
    set_work_item_tags,
    link_work_items,
    create_child_task,
    run_wiql_query,
    get_work_items_batch,
    list_work_item_comments,
    delete_work_item,
    get_my_active_stories,
    get_points_summary,
    get_story_subtasks,
    update_work_item_status,
    # Repos / git REST
    create_pull_request,
    list_repositories,
    list_branches,
    create_branch,
    list_commits,
    list_pull_requests,
    get_pull_request,
    add_pull_request_reviewer,
    set_pull_request_vote,
    complete_pull_request,
    abandon_pull_request,
    add_pull_request_comment,
    list_branch_policies,
    # Pipelines / builds
    get_pipeline_status,
    trigger_pipeline,
    diagnose_build_failure,
    list_pipeline_names,
    list_agent_pools,
    list_pool_agents,
    list_agents_used_by_run,
    list_builds,
    cancel_build,
    retry_build,
    list_build_artifacts,
    get_build_changes,
    get_build_definition,
    # Releases
    list_release_definitions,
    get_release_definition,
    list_releases,
    get_release_details,
    create_release,
    update_release_environment,
    list_release_approvals,
    update_release_approval,
    # Test
    list_test_plans,
    list_test_suites,
    list_test_cases,
    list_test_runs,
    get_test_run_results,
    # Teams
    list_team_iterations,
    get_iteration_capacities,
    list_team_members,
    # Wiki
    list_wikis,
    list_wiki_pages,
    get_wiki_page,
    create_or_update_wiki_page,
    # Dashboards
    list_dashboards,
    get_dashboard_widgets,
    # Artifacts
    list_feeds,
    list_feed_packages,
    list_package_versions,
    # Service hooks
    list_service_hook_subscriptions,
    get_service_hook_subscription,
    list_service_hook_consumers,
    delete_service_hook_subscription,
]

__all__ = [
    "ADOAPIError",
    "ALL_TOOLS",
    # Core / projects
    "list_projects",
    "get_project",
    "list_project_processes",
    # Local git
    "git_current_branch",
    "git_diff_dev_head",
    # Boards / work items
    "list_iterations",
    "list_area_paths",
    "list_project_teams",
    "list_work_item_types",
    "get_work_item_detail",
    "search_work_items",
    "create_work_item",
    "update_work_item_fields",
    "assign_work_item",
    "add_work_item_comment",
    "set_work_item_tags",
    "link_work_items",
    "create_child_task",
    "run_wiql_query",
    "get_work_items_batch",
    "list_work_item_comments",
    "delete_work_item",
    "get_my_active_stories",
    "get_points_summary",
    "get_story_subtasks",
    "update_work_item_status",
    # Repos / git REST
    "create_pull_request",
    "list_repositories",
    "list_branches",
    "create_branch",
    "list_commits",
    "list_pull_requests",
    "get_pull_request",
    "add_pull_request_reviewer",
    "set_pull_request_vote",
    "complete_pull_request",
    "abandon_pull_request",
    "add_pull_request_comment",
    "list_branch_policies",
    # Pipelines / builds
    "get_pipeline_status",
    "trigger_pipeline",
    "diagnose_build_failure",
    "list_pipeline_names",
    "list_agent_pools",
    "list_pool_agents",
    "list_agents_used_by_run",
    "list_builds",
    "cancel_build",
    "retry_build",
    "list_build_artifacts",
    "get_build_changes",
    "get_build_definition",
    # Releases
    "list_release_definitions",
    "get_release_definition",
    "list_releases",
    "get_release_details",
    "create_release",
    "update_release_environment",
    "list_release_approvals",
    "update_release_approval",
    # Test
    "list_test_plans",
    "list_test_suites",
    "list_test_cases",
    "list_test_runs",
    "get_test_run_results",
    # Teams
    "list_team_iterations",
    "get_iteration_capacities",
    "list_team_members",
    # Wiki
    "list_wikis",
    "list_wiki_pages",
    "get_wiki_page",
    "create_or_update_wiki_page",
    # Dashboards
    "list_dashboards",
    "get_dashboard_widgets",
    # Artifacts
    "list_feeds",
    "list_feed_packages",
    "list_package_versions",
    # Service hooks
    "list_service_hook_subscriptions",
    "get_service_hook_subscription",
    "list_service_hook_consumers",
    "delete_service_hook_subscription",
]
