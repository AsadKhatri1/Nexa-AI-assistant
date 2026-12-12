from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=50000)
    summary: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=100)
    tags: list[str] = Field(default_factory=list)
    is_pinned: bool = False

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, tags: list[str]) -> list[str]:
        cleaned: list[str] = []
        for tag in tags:
            normalized = tag.strip().lower()
            if normalized and normalized not in cleaned:
                cleaned.append(normalized[:50])
        return cleaned[:20]


class NoteUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    content: Optional[str] = Field(default=None, min_length=1, max_length=50000)
    summary: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=100)
    tags: Optional[list[str]] = None
    is_pinned: Optional[bool] = None

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, tags: Optional[list[str]]) -> Optional[list[str]]:
        if tags is None:
            return None
        cleaned: list[str] = []
        for tag in tags:
            normalized = tag.strip().lower()
            if normalized and normalized not in cleaned:
                cleaned.append(normalized[:50])
        return cleaned[:20]


class NoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    content: str
    summary: Optional[str] = None
    category: Optional[str] = None
    tags: list[str]
    is_pinned: bool
    created_at: datetime
    updated_at: datetime
