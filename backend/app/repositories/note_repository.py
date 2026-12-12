from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlalchemy import and_, desc, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.note import Note


class NoteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, note: Note) -> Note:
        self.session.add(note)
        await self.session.flush()
        return note

    async def get_by_id(self, user_id: UUID, note_id: UUID) -> Optional[Note]:
        stmt = select(Note).where(Note.id == note_id, Note.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def save(self, note: Note) -> Note:
        self.session.add(note)
        await self.session.flush()
        return note

    async def delete(self, note: Note) -> None:
        await self.session.delete(note)
        await self.session.flush()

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
    ) -> tuple[list[Note], int]:
        conditions = [Note.user_id == user_id]
        if category:
            conditions.append(func.lower(Note.category) == category.strip().lower())
        if pinned_only:
            conditions.append(Note.is_pinned.is_(True))

        if search and search.strip():
            query_text = search.strip()
            bind = self.session.get_bind()
            dialect_name = bind.dialect.name if bind is not None else "sqlite"
            pattern = f"%{query_text}%"
            ilike_cond = or_(
                Note.title.ilike(pattern),
                Note.content.ilike(pattern),
                Note.summary.ilike(pattern),
                Note.category.ilike(pattern),
            )
            if dialect_name == "postgresql":
                fts_cond = text(
                    "to_tsvector('english', coalesce(notes.title, '') || ' ' || "
                    "coalesce(notes.content, '') || ' ' || coalesce(notes.summary, '')) "
                    "@@ plainto_tsquery('english', :q)"
                ).bindparams(q=query_text)
                conditions.append(or_(fts_cond, ilike_cond))
            else:
                conditions.append(ilike_cond)

        where_clause = and_(*conditions)
        stmt = (
            select(Note)
            .where(where_clause)
            .order_by(desc(Note.is_pinned), desc(Note.updated_at))
        )
        result = await self.session.execute(stmt)
        all_notes = list(result.scalars().all())

        # Tag filter (works uniformly across PostgreSQL JSON and SQLite JSON)
        if tag and tag.strip():
            target_tag = tag.strip().lower()
            all_notes = [
                n for n in all_notes
                if isinstance(n.tags, list) and target_tag in [t.lower() for t in n.tags]
            ]

        total = len(all_notes)
        offset = max(0, (page - 1) * page_size)
        return all_notes[offset : offset + page_size], total

    async def count_for_user(self, user_id: UUID) -> int:
        stmt = select(func.count(Note.id)).where(Note.user_id == user_id)
        return int((await self.session.execute(stmt)).scalar_one() or 0)

    async def list_recent(self, user_id: UUID, limit: int = 5) -> list[Note]:
        stmt = (
            select(Note)
            .where(Note.user_id == user_id)
            .order_by(desc(Note.is_pinned), desc(Note.updated_at))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_categories(self, user_id: UUID) -> list[str]:
        stmt = (
            select(Note.category)
            .where(Note.user_id == user_id, Note.category.is_not(None))
            .distinct()
            .order_by(Note.category)
        )
        result = await self.session.execute(stmt)
        return [row[0] for row in result.all() if row[0]]
