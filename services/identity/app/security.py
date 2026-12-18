from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from database.models import User, UserRole
from .schemas import IdentitySummary
from .settings import (
    JWT_AUDIENCE,
    JWT_ISSUER,
    JWT_TTL_SECONDS,
    Settings,
)


password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (InvalidHashError, VerificationError):
        return False


def create_access_token(user: User, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user.id),
        "role": user.role.value,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now,
        "exp": now + timedelta(seconds=JWT_TTL_SECONDS),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def identity_summary(
    user_id: UUID,
    email: str,
    display_name: str,
    role: UserRole,
) -> IdentitySummary:
    return IdentitySummary(
        id=user_id,
        email=email,
        display_name=display_name,
        role=role,
    )
