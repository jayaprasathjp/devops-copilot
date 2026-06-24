from __future__ import annotations

import os
from typing import Any


def copilot_response_text(response: Any) -> str:
    if isinstance(response, str):
        return response.strip()

    data = getattr(response, "data", None)
    if data is not None:
        content = getattr(data, "content", None)
        if isinstance(content, str) and content.strip():
            return content.strip()

    direct_content = getattr(response, "content", None)
    if isinstance(direct_content, str) and direct_content.strip():
        return direct_content.strip()

    if isinstance(response, dict):
        if isinstance(response.get("text"), str):
            return response["text"].strip()
        if isinstance(response.get("content"), str):
            return response["content"].strip()
        if isinstance(response.get("response"), str):
            return response["response"].strip()
        if isinstance(response.get("message"), str):
            return response["message"].strip()

        content = response.get("content")
        if isinstance(content, list):
            chunks = [part.get("text", "") for part in content if isinstance(part, dict)]
            merged = "\n".join([chunk for chunk in chunks if chunk])
            if merged:
                return merged.strip()

    return str(response).strip()


async def run_copilot_prompt(prompt: str) -> str:
    try:
        from copilot import CopilotClient  # pyright: ignore[reportMissingImports]
    except ImportError as exc:
        raise RuntimeError(
            "github-copilot-sdk is not installed. Install dependencies with: pip install -r requirements.txt"
        ) from exc

    model = os.getenv("COPILOT_MODEL", "gpt-5-mini")
    client = CopilotClient()

    try:
        await client.start()
        try:
            session = await client.create_session(model=model)
        except Exception as exc:
            error_text = str(exc).lower()
            if "not available" not in error_text and "not enabled" not in error_text:
                raise

            available = await client.list_models()
            available_ids = [getattr(m, "id", "") for m in available]
            fallback_order = ["gpt-5-mini", "auto", "gpt-5.4-mini", "claude-haiku-4.5"]
            fallback_model = next((m for m in fallback_order if m in available_ids), None)
            if not fallback_model:
                raise RuntimeError(
                    f"Configured model '{model}' is unavailable and no fallback model was found. "
                    f"Available models: {available_ids}"
                ) from exc

            session = await client.create_session(model=fallback_model)

        response = await session.send_and_wait(prompt)
        description = copilot_response_text(response)
        if not description:
            raise RuntimeError("Copilot SDK returned an empty response.")
        return description
    finally:
        try:
            await client.stop()
        except Exception:
            pass
