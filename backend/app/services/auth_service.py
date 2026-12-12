from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import jwt
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import TokenResponse, UserLoginRequest, UserPublic, UserRegisterRequest
from app.utils.datetime_utils import ensure_utc


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.settings = get_settings()

    async def register(self, payload: UserRegisterRequest) -> TokenResponse:
        existing = await self.users.get_by_email(payload.email)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address already exists.",
            )

        user = await self.users.create(
            email=payload.email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name,
            timezone_name=payload.timezone,
        )
        response = await self._issue_tokens(user)
        await self.session.commit()
        return response

    async def login(self, payload: UserLoginRequest) -> TokenResponse:
        user = await self.users.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account is inactive.",
            )

        response = await self._issue_tokens(user)
        await self.session.commit()
        return response

    async def refresh(self, raw_refresh_token: str) -> TokenResponse:
        try:
            claims = decode_token(raw_refresh_token, expected_type="refresh")
        except jwt.PyJWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token.",
            )

        token_hash = hash_token(raw_refresh_token)
        stored = await self.users.get_refresh_token_by_hash(token_hash)
        now = datetime.now(timezone.utc)
        if stored is None or stored.revoked_at is not None or ensure_utc(stored.expires_at) <= now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked or expired.",
            )

        user_id = UUID(claims["sub"])
        user = await self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive.",
            )

        # Rotate refresh token
        await self.users.revoke_refresh_token(stored)
        response = await self._issue_tokens(user)
        await self.session.commit()
        return response

    async def logout(self, user_id: UUID, raw_refresh_token: Optional[str] = None) -> None:
        if raw_refresh_token:
            stored = await self.users.get_refresh_token_by_hash(hash_token(raw_refresh_token))
            if stored is not None and stored.user_id == user_id and stored.revoked_at is None:
                await self.users.revoke_refresh_token(stored)
        else:
            await self.users.revoke_all_user_refresh_tokens(user_id)
        await self.session.commit()

    async def _issue_tokens(self, user: User) -> TokenResponse:
        access_token = create_access_token(subject=user.id)
        refresh_token, refresh_exp, jti = create_refresh_token(subject=user.id)
        await self.users.store_refresh_token(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            jti=jti,
            expires_at=refresh_exp,
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=self.settings.access_token_expire_minutes * 60,
            user=UserPublic.model_validate(user),
        )
