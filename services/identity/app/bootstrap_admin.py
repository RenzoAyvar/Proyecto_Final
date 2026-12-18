from __future__ import annotations

from getpass import getpass

from argon2 import PasswordHasher
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.models import User, UserRole
from .settings import database_url_from_environment


def main() -> None:
    try:
        email = str(TypeAdapter(EmailStr).validate_python(input("Administrator email: ")))
    except ValidationError:
        raise SystemExit("A valid email address is required") from None
    email = email.strip().lower()

    password = getpass("Administrator password (12-128 characters): ")
    confirmation = getpass("Confirm administrator password: ")
    if password != confirmation or not 12 <= len(password) <= 128:
        raise SystemExit("Passwords must match and contain 12-128 characters")

    engine = create_engine(database_url_from_environment(), pool_pre_ping=True)
    try:
        with Session(engine) as session, session.begin():
            if session.scalar(select(User.id).where(User.email == email)) is not None:
                raise SystemExit("An account with that email already exists")
            session.add(
                User(
                    email=email,
                    display_name="Administrator",
                    password_hash=PasswordHasher().hash(password),
                    role=UserRole.ADMIN,
                    is_active=True,
                )
            )
    except IntegrityError:
        raise SystemExit("The administrator account could not be created") from None
    finally:
        engine.dispose()

    print("Administrator account created.")


if __name__ == "__main__":
    main()
