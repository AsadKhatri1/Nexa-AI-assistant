from __future__ import annotations

import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.registry import ToolExecutor, get_openai_tool_definitions
from app.core.security import hash_password
from app.repositories.note_repository import NoteRepository
from app.repositories.task_repository import TaskRepository
from app.repositories.user_repository import UserRepository
from app.services.ai_service import AIService


class FakeLLMClient:
    """Deterministic OpenAI-compatible mock client for testing multi-step tool calling."""

    def __init__(self, scripted_responses: list[SimpleNamespace]) -> None:
        self._responses = list(scripted_responses)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        assert self._responses, "No more scripted LLM responses"
        return self._responses.pop(0)


def _llm_tool_call_response(calls: list[tuple[str, str, dict]]) -> SimpleNamespace:
    tool_calls = [
        SimpleNamespace(
            id=cid,
            type="function",
            function=SimpleNamespace(name=name, arguments=json.dumps(args)),
        )
        for cid, name, args in calls
    ]
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=tool_calls))]
    )


def _llm_text_response(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text, tool_calls=[]))]
    )


@pytest.mark.asyncio
async def test_all_15_tools_registered_with_valid_schemas():
    defs = get_openai_tool_definitions()
    names = {d["function"]["name"] for d in defs}
    expected = {
        "create_task",
        "get_tasks",
        "get_task_by_id",
        "update_task",
        "complete_task",
        "delete_task",
        "reschedule_task",
        "get_upcoming_tasks",
        "create_note",
        "get_notes",
        "search_notes",
        "update_note",
        "delete_note",
        "get_current_datetime",
        "get_user_preferences",
    }
    assert names == expected


@pytest.mark.asyncio
async def test_multi_intent_ai_creates_task_and_note(db_session: AsyncSession, fake_queue):
    users = UserRepository(db_session)
    user = await users.create(
        email="ai_user@example.com",
        hashed_password=hash_password("Password123!"),
        full_name="Jordan Lee",
        timezone_name="America/New_York",
    )
    await db_session.commit()

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    fake_llm = FakeLLMClient(
        [
            _llm_tool_call_response(
                [
                    (
                        "call_1",
                        "create_task",
                        {
                            "title": "Client meeting",
                            "due_date": tomorrow,
                            "due_time": "15:00",
                            "priority": "high",
                        },
                    ),
                    (
                        "call_2",
                        "create_note",
                        {
                            "title": "Client Proposal Format Preference",
                            "content": "The client wants the proposal delivered in PDF format.",
                            "summary": "Deliver proposal as PDF",
                            "category": "Client",
                            "tags": ["client", "pdf"],
                        },
                    ),
                ]
            ),
            _llm_text_response(
                "I've scheduled your client meeting for tomorrow at 3:00 PM (with a reminder at 2:00 PM) and saved a note that the client wants the proposal in PDF format."
            ),
        ]
    )

    ai_service = AIService(db_session, llm_client=fake_llm)
    res = await ai_service.chat(
        user,
        message="Tomorrow I have a meeting at 3 PM, and remember that the client wants the proposal in PDF.",
    )

    assert "CREATE_TASK" in res.intents
    assert "CREATE_NOTE" in res.intents
    assert len(res.tool_executions) == 2
    assert all(t.success for t in res.tool_executions)

    # Verify both records actually persisted in DB scoped to user
    tasks, total_tasks = await TaskRepository(db_session).list_tasks(user.id)
    notes, total_notes = await NoteRepository(db_session).list_notes(user.id)
    assert total_tasks == 1
    assert tasks[0].title == "Client meeting"
    assert total_notes == 1
    assert "PDF" in notes[0].content

    # Verify conversation history persisted
    conv_detail = await ai_service.get_conversation(user.id, res.conversation_id)
    assert len(conv_detail.messages) == 2
    assert conv_detail.messages[0].role == "user"
    assert conv_detail.messages[1].role == "assistant"


@pytest.mark.asyncio
async def test_ambiguous_date_triggers_clarification_without_mutation(
    db_session: AsyncSession, fake_queue
):
    users = UserRepository(db_session)
    user = await users.create(
        email="clarify@example.com",
        hashed_password=hash_password("Password123!"),
        full_name="Sam Rivera",
        timezone_name="UTC",
    )
    await db_session.commit()

    fake_llm = FakeLLMClient(
        [
            _llm_text_response(
                "Could you clarify which date and time you'd like me to move your assignment deadline to?"
            )
        ]
    )

    ai_service = AIService(db_session, llm_client=fake_llm)
    res = await ai_service.chat(user, message="Move my assignment to sometime later")

    assert res.intents == ["CLARIFICATION_REQUIRED"]
    assert res.tool_executions == []
    _, total_tasks = await TaskRepository(db_session).list_tasks(user.id)
    assert total_tasks == 0


@pytest.mark.asyncio
async def test_tool_executor_validation_and_duplicate_protection(
    db_session: AsyncSession, fake_queue
):
    users = UserRepository(db_session)
    user = await users.create(
        email="tools@example.com",
        hashed_password=hash_password("Password123!"),
        full_name="Taylor",
        timezone_name="UTC",
    )
    await db_session.commit()

    executor = ToolExecutor(db_session, user)

    # Unknown tool fails gracefully
    unknown = await executor.execute("c0", "drop_database", {})
    assert unknown.success is False
    assert "Unknown tool" in (unknown.error or "")

    # Invalid Pydantic input fails gracefully
    bad_args = await executor.execute("c1", "create_task", {"title": ""})
    assert bad_args.success is False
    assert "Validation error" in (bad_args.error or "")

    # Duplicate prevention
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    first = await executor.execute(
        "c2",
        "create_task",
        {"title": "Pay rent", "due_date": tomorrow, "due_time": "10:00"},
    )
    assert first.success is True
    assert "task" in first.result

    second = await executor.execute(
        "c3",
        "create_task",
        {"title": "Pay rent", "due_date": tomorrow, "due_time": "10:00"},
    )
    assert second.success is True
    assert second.result.get("duplicate_detected") is True
