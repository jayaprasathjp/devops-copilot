from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from graph import app_graph
from langgraph.types import Command


class InvokeRequest(BaseModel):
    user_input: str = Field(..., min_length=1)
    thread_id: str | None = None


class ResumeRequest(BaseModel):
    thread_id: str
    approved: bool
    feedback: str | None = None


app = FastAPI(title="LangGraph ADO Controller", version="1.0.0")


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/graph/invoke")
async def invoke_graph(payload: InvokeRequest) -> dict:
    thread_id = payload.thread_id or str(uuid4())

    try:
        state = {
            "user_input": payload.user_input,
            "thread_id": thread_id,
            "messages": [{"role": "user", "content": payload.user_input}],
        }
        result = await app_graph.ainvoke(state, config=_config(thread_id))
        interrupted = "__interrupt__" in result

        return {
            "thread_id": thread_id,
            "interrupted": interrupted,
            "state": result,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Graph invoke failed: {exc}") from exc


@app.post("/graph/resume")
async def resume_graph(payload: ResumeRequest) -> dict:
    try:
        resumed = await app_graph.ainvoke(
            Command(resume={"approved": payload.approved, "feedback": payload.feedback}),
            config=_config(payload.thread_id),
        )
        return {
            "thread_id": payload.thread_id,
            "interrupted": "__interrupt__" in resumed,
            "state": resumed,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Graph resume failed: {exc}") from exc
