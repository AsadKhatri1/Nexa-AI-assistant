from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.note import NoteCreate, NoteResponse, NoteUpdate
from app.schemas.task import PaginatedResponse
from app.services.note_service import NoteService

router = APIRouter(prefix="/notes", tags=["Notes"])


@router.get("/search", response_model=list[NoteResponse])
async def search_notes(
    q: str = Query(min_length=1, max_length=200),
    category: Optional[str] = Query(default=None),
    tag: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[NoteResponse]:
    service = NoteService(session)
    return await service.search_notes(
        current_user.id, q, category=category, tag=tag, limit=limit
    )


@router.get("", response_model=PaginatedResponse[NoteResponse])
async def list_notes(
    category: Optional[str] = Query(default=None),
    tag: Optional[str] = Query(default=None),
    pinned_only: bool = Query(default=False),
    search: Optional[str] = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> PaginatedResponse[NoteResponse]:
    service = NoteService(session)
    return await service.list_notes(
        current_user.id,
        category=category,
        tag=tag,
        pinned_only=pinned_only,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=NoteResponse, status_code=status.HTTP_201_CREATED)
async def create_note(
    payload: NoteCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> NoteResponse:
    service = NoteService(session)
    return await service.create_note(current_user.id, payload)


@router.get("/{note_id}", response_model=NoteResponse)
async def get_note(
    note_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> NoteResponse:
    service = NoteService(session)
    return await service.get_note(current_user.id, note_id)


@router.patch("/{note_id}", response_model=NoteResponse)
async def update_note(
    note_id: UUID,
    payload: NoteUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> NoteResponse:
    service = NoteService(session)
    return await service.update_note(current_user.id, note_id, payload)


@router.delete("/{note_id}", response_model=MessageResponse)
async def delete_note(
    note_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    service = NoteService(session)
    await service.delete_note(current_user.id, note_id)
    return MessageResponse(message="Note deleted successfully.")
