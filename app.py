from __future__ import annotations

import asyncio
import sys
from typing import Any
from uuid import uuid4

import chainlit as cl
from langgraph.types import Command

from graph import app_graph


if sys.platform == "win32":
    # Avoid noisy WinError 10054 transport shutdown traces with Proactor on Windows.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _last_assistant_message(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if message.get("role") in {"assistant", "system"}:
            return str(message.get("content", ""))
    return "No response generated."


@cl.on_chat_start
async def on_chat_start() -> None:
    thread_id = str(uuid4())
    cl.user_session.set("thread_id", thread_id)

    actions = [
        cl.Action(name="starter_review", label="Review My Changes", payload={"prompt": "Review my changes and draft a PR"}),
        cl.Action(name="starter_build", label="Check Build Status", payload={"prompt": "build status 123"}),
        cl.Action(name="starter_stories", label="My Active Stories", payload={"prompt": "show my active stories"}),
    ]

    await cl.Message(
        content=(
            "Welcome to the LangGraph ADO Controller.\n\n"
            "I can help with pull request creation, work item operations, and pipeline diagnostics.\n"
            "Choose a quick action below or type your own request."
        ),
        actions=actions,
    ).send()


@cl.action_callback("starter_review")
@cl.action_callback("starter_build")
@cl.action_callback("starter_stories")
async def starter_action(action: cl.Action) -> None:
    prompt = action.payload.get("prompt", "")
    if prompt:
        await on_message(cl.Message(content=prompt))


async def _run_graph_with_steps(payload: dict[str, Any], thread_id: str) -> dict[str, Any]:
    final_state: dict[str, Any] = {}

    async for update in app_graph.astream(payload, config=_config(thread_id), stream_mode="updates"):
        for node_name, node_update in update.items():
            async with cl.Step(name=f"Graph Node: {node_name}", type="tool") as step:
                if isinstance(node_update, dict):
                    msg = ""
                    messages = node_update.get("messages", [])
                    if isinstance(messages, list) and messages:
                        last_message = messages[-1]
                        if isinstance(last_message, dict):
                            msg = str(last_message.get("content", ""))

                    if not msg:
                        if node_update.get("error"):
                            msg = f"Error: {node_update['error']}"
                        elif node_update.get("intent"):
                            msg = f"Intent: {node_update['intent']}"
                        else:
                            msg = "Step completed"

                    setattr(step, "output", msg)
                else:
                    setattr(step, "output", str(node_update))

                if isinstance(node_update, dict):
                    final_state.update(node_update)

        if "__interrupt__" in update:
            final_state["__interrupt__"] = update["__interrupt__"]

    return final_state


@cl.on_message
async def on_message(message: cl.Message) -> None:
    thread_id = cl.user_session.get("thread_id")
    if not thread_id:
        thread_id = str(uuid4())
        cl.user_session.set("thread_id", thread_id)

    payload = {
        "thread_id": thread_id,
        "user_input": message.content,
        "messages": [{"role": "user", "content": message.content}],
    }

    try:
        state = await _run_graph_with_steps(payload, thread_id)

        if "__interrupt__" in state:
            action = await cl.AskActionMessage(
                content="PR description is ready. Approve PR creation in Azure DevOps?",
                actions=[
                    cl.Action(name="approve_pr", label="Approve", payload={"approved": True}),
                    cl.Action(name="reject_pr", label="Reject", payload={"approved": False}),
                ],
                timeout=300,
            ).send()

            if not action:
                await cl.Message(content="Approval timed out. PR creation paused.").send()
                return

            payload = action.get("payload", {})
            approved = bool(payload.get("approved", False))
            resumed = await app_graph.ainvoke(
                Command(resume={"approved": approved, "feedback": None}),
                config=_config(thread_id),
            )

            if approved:
                response = _last_assistant_message(resumed.get("messages", []))
                await cl.Message(content=response).send()
            else:
                await cl.Message(content="PR creation aborted. Share revision notes and I will regenerate the description.").send()
            return

        response = _last_assistant_message(state.get("messages", []))
        await cl.Message(content=response).send()

    except Exception as exc:
        await cl.Message(content=f"Controller error: {exc}").send()
