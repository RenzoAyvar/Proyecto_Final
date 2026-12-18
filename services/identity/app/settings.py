from __future__ import annotations

import os
from dataclasses import dataclass

from sqlalchemy.exc import ArgumentError
from sqlalchemy.engine import make_url


JWT_ISSUER = "edutrack-identity"
JWT_AUDIENCE = "edutrack-services"
JWT_TTL_SECONDS = 1800
MIN_JWT_SECRET_BYTES = 32


def database_url_from_environment() -> str:
    value = os.environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL must be supplied through external configuration")

    try:
        url = make_url(value)
    except ArgumentError:
        raise RuntimeError("DATABASE_URL is not a valid SQLAlchemy URL") from None
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("Identity Service requires a PostgreSQL DATABASE_URL")
    return url.render_as_string(hide_password=False)


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    jwt_secret: str

    @classmethod
    def from_environment(cls) -> Settings:
        database_url = database_url_from_environment()
        jwt_secret = os.environ.get("JWT_SECRET", "")
        if (
            len(jwt_secret.encode("utf-8")) < MIN_JWT_SECRET_BYTES
            or any(
                marker in jwt_secret.casefold()
                for marker in ("replace-with", "change-me", "example-secret")
            )
        ):
            raise RuntimeError(
                "JWT_SECRET must be an externally configured secret of at least 32 bytes"
            )
        return cls(database_url=database_url, jwt_secret=jwt_secret)
