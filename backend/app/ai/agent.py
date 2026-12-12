from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any, Optional

from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.prompts import build_system_prompt
from app.ai.tools.registry import ToolExecutor, ToolResult, get_openai_tool_definitions
from app.core.config import get_settings
from app.models.conversation import Message
from app.models.user import User

logger = logging.getLogger(__name__)


@dataclass
class AgentRunResult:
    content: str
    tool_executions: list[ToolResult] = field(default_factory=list)
    intents: list[str] = field(default_factory=list)
    model: str = ""


def _create_openrouter_client() -> AsyncOpenAI:
    settings = get_settings()
    if not settings.openrouter_api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not configured. Add your OpenRouter API key to backend/.env."
        )
    return AsyncOpenAI(
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        default_headers={
            "HTTP-Referer": settings.openrouter_site_url,
            "X-Title": settings.openrouter_app_name,
        },
    )


def _derive_intents(tool_executions: list[ToolResult], reply_text: str) -> list[str]:
    intents: list[str] = []
    for exe in tool_executions:
        if exe.intent not in intents and exe.intent != "GENERAL_CONVERSATION":
            intents.append(exe.intent)
    if not intents:
        lower = reply_text.lower()
        clarification_markers = (
            "could you clarify",
            "which ",
            "what time",
            "what date",
            "please confirm",
            "would you like me to",
            "can you specify",
            "?",
        )
        if any(m in lower for m in clarification_markers) and "?" in reply_text:
            intents.append("CLARIFICATION_REQUIRED")
        else:
            intents.append("GENERAL_CONVERSATION")
    return intents


def _build_llm_messages(
    user: User, history: list[Message], new_user_message: str
) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": build_system_prompt(user)}
    ]
    for msg in history:
        if msg.role in ("user", "assistant"):
            messages.append({"role": msg.role, "content": msg.content})
    messages.append({"role": "user", "content": new_user_message})
    return messages


class NexaAgent:
    """Multi-intent AI agent using OpenRouter tool/function calling."""

    def __init__(
        self,
        session: AsyncSession,
        user: User,
        client: Optional[AsyncOpenAI] = None,
        model: Optional[str] = None,
    ) -> None:
        self.session = session
        self.user = user
        self.settings = get_settings()
        self.model = model or self.settings.openrouter_model
        self._client = client
        self.executor = ToolExecutor(session, user)
        self.tools = get_openai_tool_definitions()

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = _create_openrouter_client()
        return self._client

    async def run(
        self, history: list[Message], user_message: str
    ) -> AgentRunResult:
        client = self._get_client()
        messages = _build_llm_messages(self.user, history, user_message)
        tool_executions: list[ToolResult] = []
        final_content = ""

        for _ in range(self.settings.ai_max_tool_iterations):
            response = await client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=self.tools,
                tool_choice="auto",
                temperature=self.settings.ai_temperature,
            )
            choice = response.choices[0]
            assistant_msg = choice.message
            tool_calls = assistant_msg.tool_calls or []

            if not tool_calls:
                final_content = (assistant_msg.content or "").strip()
                break

            # Append assistant message containing tool call requests
            messages.append(
                {
                    "role": "assistant",
                    "content": assistant_msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments or "{}",
                            },
                        }
                        for tc in tool_calls
                    ],
                }
            )

            # Validate and execute each proposed tool call via FastAPI services
            for tc in tool_calls:
                raw_args = _safe_parse_json(tc.function.arguments)
                result = await self.executor.execute(tc.id, tc.function.name, raw_args)
                tool_executions.append(result)
                tool_payload = (
                    {"success": True, **result.result}
                    if result.success
                    else {"success": False, "error": result.error}
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.function.name,
                        "content": json.dumps(tool_payload, default=str),
                    }
                )
        else:
            final_content = (
                "I executed several actions for your request. Please check your tasks or notes "
                "and let me know if you need anything else."
            )

        intents = _derive_intents(tool_executions, final_content)
        return AgentRunResult(
            content=final_content,
            tool_executions=tool_executions,
            intents=intents,
            model=self.model,
        )

    async def stream_run(
        self, history: list[Message], user_message: str
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Stream tool execution progress and assistant response tokens as structured events."""
        client = self._get_client()
        messages = _build_llm_messages(self.user, history, user_message)
        tool_executions: list[ToolResult] = []
        final_content_parts: list[str] = []

        for _ in range(self.settings.ai_max_tool_iterations):
            stream = await client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=self.tools,
                tool_choice="auto",
                temperature=self.settings.ai_temperature,
                stream=True,
            )

            iteration_text_parts: list[str] = []
            tool_calls_acc: dict[int, dict[str, Any]] = {}

            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta is None:
                    continue

                if delta.content:
                    iteration_text_parts.append(delta.content)
                    yield {"event": "token", "data": {"delta": delta.content}}

                if delta.tool_calls:
                    for tc_delta in delta.tool_calls:
                        idx = tc_delta.index
                        entry = tool_calls_acc.setdefault(
                            idx,
                            {"id": "", "name": "", "arguments": ""},
                        )
                        if tc_delta.id:
                            entry["id"] = tc_delta.id
                        if tc_delta.function:
                            if tc_delta.function.name:
                                entry["name"] += tc_delta.function.name
                            if tc_delta.function.arguments:
                                entry["arguments"] += tc_delta.function.arguments

            if not tool_calls_acc:
                final_content_parts.extend(iteration_text_parts)
                break

            ordered_calls = [tool_calls_acc[i] for i in sorted(tool_calls_acc.keys())]
            messages.append(
                {
                    "role": "assistant",
                    "content": "".join(iteration_text_parts),
                    "tool_calls": [
                        {
                            "id": tc["id"] or f"call_{i}",
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": tc["arguments"] or "{}",
                            },
                        }
                        for i, tc in enumerate(ordered_calls)
                    ],
                }
            )

            for i, tc in enumerate(ordered_calls):
                call_id = tc["id"] or f"call_{i}"
                raw_args = _safe_parse_json(tc["arguments"])
                yield {
                    "event": "tool_start",
                    "data": {
                        "tool_call_id": call_id,
                        "name": tc["name"],
                        "arguments": raw_args,
                    },
                }

                result = await self.executor.execute(call_id, tc["name"], raw_args)
                tool_executions.append(result)
                yield {
                    "event": "tool_result",
                    "data": {
                        "tool_call_id": result.tool_call_id,
                        "name": result.name,
                        "arguments": result.arguments,
                        "success": result.success,
                        "result": result.result,
                        "error": result.error,
                    },
                }

                tool_payload = (
                    {"success": True, **result.result}
                    if result.success
                    else {"success": False, "error": result.error}
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "name": tc["name"],
                        "content": json.dumps(tool_payload, default=str),
                    }
                )

        final_content = "".join(final_content_parts).strip()
        intents = _derive_intents(tool_executions, final_content)
        yield {
            "event": "final",
            "data": AgentRunResult(
                content=final_content,
                tool_executions=tool_executions,
                intents=intents,
                model=self.model,
            ),
        }


def _safe_parse_json(raw: Optional[str]) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}
