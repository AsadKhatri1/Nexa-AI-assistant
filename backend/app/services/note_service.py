from __future__ import annotations

import math
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.note import Note
from app.repositories.note_repository import NoteRepository
from app.schemas.note import NoteCreate, NoteResponse, NoteUpdate
from app.schemas.task import PaginatedResponse
from app.utils.security_filters import detect_sensitive_credentials


class NoteService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.notes = NoteRepository(session)

    async def create_note(self, user_id: UUID, payload: NoteCreate) -> NoteResponse:
        self._guard_sensitive_content(payload.title, payload.content, payload.summary)
        note = Note(
            user_id=user_id,
            title=payload.title.strip(),
            content=payload.content.strip(),
            summary=payload.summary.strip() if payload.summary else None,
            category=payload.category.strip() if payload.category else None,
            tags=payload.tags,
            is_pinned=payload.is_pinned,
        )
        await self.notes.create(note)
        await self.session.commit()
        await self.session.refresh(note)
        return NoteResponse.model_validate(note)

    async def get_note(self, user_id: UUID, note_id: UUID) -> NoteResponse:
        note = await self.notes.get_by_id(user_id, note_id)
        if note is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Note not found.",
            )
        return NoteResponse.model_validate(note)

    async def list_notes(
        self,
        user_id: UUID,
        *,
        category: Optional[str] = None,
        tag: Optional[str] = None,
        pinned_only: bool = False,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[NoteResponse]:
        items, total = await self.notes.list_notes(
            user_id,
            category=category,
            tag=tag,
            pinned_only=pinned_only,
            search=search,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PaginatedResponse(
            items=[NoteResponse.model_validate(n) for n in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def search_notes(
        self,
        user_id: UUID,
        query: str,
        *,
        category: Optional[str] = None,
        tag: Optional[str] = None,
        limit: int = 20,
    ) -> list[NoteResponse]:
        items, _ = await self.notes.list_notes(
            user_id,
            category=category,
            tag=tag,
            search=query,
            page=1,
            page_size=limit,
        )
        return [NoteResponse.model_validate(n) for n in items]

    async def update_note(
        self, user_id: UUID, note_id: UUID, payload: NoteUpdate
    ) -> NoteResponse:
        note = await self.notes.get_by_id(user_id, note_id)
        if note is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Note not found.",
            )

        new_title = payload.title.strip() if payload.title is not None else note.title
        new_content = payload.content.strip() if payload.content is not None else note.content
        new_summary = payload.summary.strip() if payload.summary is not None else note.summary
        self._guard_sensitive_content(new_title, new_content, new_summary)

        note.title = new_title
        note.content = new_content
        if payload.summary is not None:
            note.summary = new_summary or None
        if payload.category is not None:
            note.category = payload.category.strip() or None
        if payload.tags is not None:
            note.tags = payload.tags
        if payload.is_pinned is not None:
            note.is_pinned = payload.is_pinned

        await self.notes.save(note)
        await self.session.commit()
        await self.session.refresh(note)
        return NoteResponse.model_validate(note)

    async def delete_note(self, user_id: UUID, note_id: UUID) -> None:
        note = await self.notes.get_by_id(user_id, note_id)
        if note is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Note not found.",
            )
        await self.notes.delete(note)
        await self.session.commit()

    def _guard_sensitive_content(
        self, title: str, content: str, summary: Optional[str] = None
    ) -> None:
        combined = "\n".join(filter(None, [title, content, summary]))
        warning = detect_sensitive_credentials(combined)
        if warning:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=warning,
            )
