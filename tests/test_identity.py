from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import jwt
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from alembic import command
from alembic.config import Config
from database.models import Course, Enrollment, Student, User, UserRole
from database.seed import seed_demo_data
from services.identity.app.main import app
from services.identity.app.security import hash_password, verify_password
from services.identity.app.settings import JWT_AUDIENCE, JWT_ISSUER, Settings


def test_malformed_password_hash_is_rejected() -> None:
    assert not verify_password("not-an-argon2-hash", "Any-Test-Password-123")


@pytest.fixture
def identity_context(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Engine]]:
    admin_url_value = os.environ.get("TEST_DATABASE_ADMIN_URL")
    if not admin_url_value:
        pytest.skip("Set TEST_DATABASE_ADMIN_URL to run Identity PostgreSQL tests")

    admin_url = make_url(admin_url_value)
    database_name = f"edutrack_identity_test_{uuid4().hex}"
    admin_engine = create_engine(admin_url)
    database_engine: Engine | None = None
    created = False

    try:
        with admin_engine.connect().execution_options(
            isolation_level="AUTOCOMMIT"
        ) as connection:
            connection.exec_driver_sql(f'CREATE DATABASE "{database_name}"')
            created = True

        test_url = admin_url.set(database=database_name)
        database_url = test_url.render_as_string(hide_password=False)
        jwt_secret = secrets.token_urlsafe(48)
        monkeypatch.setenv("DATABASE_URL", database_url)
        monkeypatch.setenv("JWT_SECRET", jwt_secret)

        config = Config(str(Path(__file__).parents[1] / "database" / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
        command.upgrade(config, "head")

        database_engine = create_engine(test_url, pool_pre_ping=True)
        with TestClient(app) as client:
            yield client, database_engine
    finally:
        if database_engine is not None:
            database_engine.dispose()
        if created:
            with admin_engine.connect().execution_options(
                isolation_level="AUTOCOMMIT"
            ) as connection:
                connection.exec_driver_sql(
                    f'DROP DATABASE "{database_name}" WITH (FORCE)'
                )
        admin_engine.dispose()


def create_admin(engine: Engine, email: str = "admin@example.com") -> User:
    user = User(
        email=email,
        display_name="Test Administrator",
        password_hash=hash_password("Admin-Test-Password-123"),
        role=UserRole.ADMIN,
        is_active=True,
    )
    with Session(engine, expire_on_commit=False) as session, session.begin():
        session.add(user)
        session.flush()
    return user


def login(client: TestClient, email: str, password: str) -> str:
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_login_uses_argon2id_and_issues_30_minute_jwt(
    identity_context: tuple[TestClient, Engine],
) -> None:
    client, engine = identity_context
    jwt_secret = client.app.state.settings.jwt_secret
    user = create_admin(engine)

    response = client.post(
        "/api/auth/login",
        json={"email": user.email, "password": "Admin-Test-Password-123"},
    )
    assert response.status_code == 200
    body = response.json()
    claims = jwt.decode(
        body["access_token"],
        jwt_secret,
        algorithms=["HS256"],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
    )
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 1800
    assert claims["exp"] - claims["iat"] == 1800
    assert claims["role"] == "admin"
    assert body["user"]["id"] == str(user.id)

    with Session(engine) as session:
        stored = session.get(User, user.id)
    assert stored is not None
    assert stored.password_hash.startswith("$argon2id$")
    assert PasswordHasher().verify(
        stored.password_hash,
        "Admin-Test-Password-123",
    )

    current = client.get("/api/auth/me", headers=bearer(body["access_token"]))
    assert current.status_code == 200
    assert current.json()["email"] == user.email
    logout_response = client.post(
        "/api/auth/logout",
        headers=bearer(body["access_token"]),
    )
    assert logout_response.status_code == 204
    assert client.get(
        "/api/auth/me",
        headers=bearer(body["access_token"]),
    ).status_code == 200


def test_invalid_expired_and_tampered_tokens_are_rejected(
    identity_context: tuple[TestClient, Engine],
) -> None:
    client, engine = identity_context
    jwt_secret = client.app.state.settings.jwt_secret
    user = create_admin(engine)
    now = datetime.now(timezone.utc)
    expired_token = jwt.encode(
        {
            "sub": str(user.id),
            "role": "admin",
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "iat": now - timedelta(minutes=31),
            "exp": now - timedelta(minutes=1),
        },
        jwt_secret,
        algorithm="HS256",
    )
    wrong_signature = jwt.encode(
        {
            "sub": str(user.id),
            "role": "admin",
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        secrets.token_urlsafe(48),
        algorithm="HS256",
    )

    for token in ("not-a-jwt", expired_token, wrong_signature):
        response = client.get("/api/auth/me", headers=bearer(token))
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"


def test_login_failures_are_generic_and_disabled_accounts_cannot_authenticate(
    identity_context: tuple[TestClient, Engine],
) -> None:
    client, engine = identity_context
    inactive = User(
        email="inactive@example.com",
        display_name="Inactive",
        password_hash=hash_password("Inactive-Test-Password-123"),
        role=UserRole.ADMIN,
        is_active=False,
    )
    malformed_hash = User(
        email="malformed-hash@example.com",
        display_name="Malformed Hash",
        password_hash="not-an-argon2-hash",
        role=UserRole.ADMIN,
        is_active=True,
    )
    with Session(engine, expire_on_commit=False) as session, session.begin():
        session.add_all((inactive, malformed_hash))

    responses = [
        client.post(
            "/api/auth/login",
            json={"email": "missing@example.com", "password": "Wrong-Test-Password-123"},
        ),
        client.post(
            "/api/auth/login",
            json={"email": inactive.email, "password": "Wrong-Test-Password-123"},
        ),
        client.post(
            "/api/auth/login",
            json={
                "email": inactive.email,
                "password": "Inactive-Test-Password-123",
            },
        ),
        client.post(
            "/api/auth/login",
            json={
                "email": malformed_hash.email,
                "password": "Any-Test-Password-123",
            },
        ),
    ]
    assert [response.status_code for response in responses] == [401, 401, 401, 401]
    assert len({response.json()["error"]["code"] for response in responses}) == 1
    assert len({response.json()["error"]["message"] for response in responses}) == 1


def test_registration_and_user_management_are_admin_only(
    identity_context: tuple[TestClient, Engine],
) -> None:
    client, engine = identity_context
    administrator = create_admin(engine)
    admin_token = login(client, administrator.email, "Admin-Test-Password-123")

    unauthenticated = client.get("/api/users")
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["error"]["request_id"]

    teacher_response = client.post(
        "/api/users",
        headers=bearer(admin_token),
        json={
            "email": "teacher@example.com",
            "display_name": "Test Teacher",
            "role": "teacher",
            "password": "Teacher-Test-Password-123",
        },
    )
    assert teacher_response.status_code == 201
    teacher = teacher_response.json()
    assert teacher["teacher_id"]
    assert "password_hash" not in teacher
    assert "password" not in teacher

    teacher_token = login(
        client,
        "teacher@example.com",
        "Teacher-Test-Password-123",
    )
    assert client.get("/api/users", headers=bearer(teacher_token)).status_code == 403
    assert client.post(
        "/api/users",
        headers=bearer(teacher_token),
        json={
            "email": "privilege@example.com",
            "display_name": "Privilege Attempt",
            "role": "admin",
            "password": "Privilege-Test-Password-123",
        },
    ).status_code == 403

    missing_profile = client.post(
        "/api/users",
        headers=bearer(admin_token),
        json={
            "email": "student@example.com",
            "display_name": "Test Student",
            "role": "student",
            "password": "Student-Test-Password-123",
        },
    )
    assert missing_profile.status_code == 422
    assert missing_profile.json()["error"]["code"] == "validation_error"
    assert "Student-Test-Password-123" not in missing_profile.text


def test_admin_can_create_update_list_and_change_account_role_atomically(
    identity_context: tuple[TestClient, Engine],
) -> None:
    client, engine = identity_context
    administrator = create_admin(engine)
    admin_token = login(client, administrator.email, "Admin-Test-Password-123")
    headers = bearer(admin_token)

    created = client.post(
        "/api/users",
        headers=headers,
        json={
            "email": "student@example.com",
            "display_name": "Test Student",
            "role": "student",
            "password": "Student-Test-Password-123",
            "student_code": "TEST-100",
        },
    )
    assert created.status_code == 201
    student = created.json()
    assert student["student_id"]
    assert student["teacher_id"] is None
    assert "password_hash" not in student
    assert "Student-Test-Password-123" not in created.text

    with Session(engine) as session:
        stored = session.scalar(select(User).where(User.email == "student@example.com"))
    assert stored is not None
    assert stored.password_hash.startswith("$argon2id$")

    listing = client.get("/api/users?role=student", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == student["id"]

    updated = client.put(
        f"/api/users/{student['id']}",
        headers=headers,
        json={
            "email": "student.updated@example.com",
            "display_name": "Updated Student",
            "role": "student",
            "student_code": "TEST-101",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["email"] == "student.updated@example.com"
    assert updated.json()["student_id"] == student["student_id"]

    changed_role = client.put(
        f"/api/users/{student['id']}",
        headers=headers,
        json={
            "email": "student.updated@example.com",
            "display_name": "Updated Teacher",
            "role": "teacher",
        },
    )
    assert changed_role.status_code == 200
    assert changed_role.json()["role"] == "teacher"
    assert changed_role.json()["student_id"] is None
    assert changed_role.json()["teacher_id"]


def test_deactivation_rejects_login_and_existing_tokens(
    identity_context: tuple[TestClient, Engine],
) -> None:
    client, engine = identity_context
    administrator = create_admin(engine)
    admin_token = login(client, administrator.email, "Admin-Test-Password-123")
    created = client.post(
        "/api/users",
        headers=bearer(admin_token),
        json={
            "email": "active.student@example.com",
            "display_name": "Active Student",
            "role": "student",
            "password": "Active-Student-Password-123",
            "student_code": "ACTIVE-1",
        },
    )
    assert created.status_code == 201
    student_token = login(
        client,
        "active.student@example.com",
        "Active-Student-Password-123",
    )

    disabled = client.patch(
        f"/api/users/{created.json()['id']}/active",
        headers=bearer(admin_token),
        json={"is_active": False},
    )
    assert disabled.status_code == 204
    assert client.get("/api/auth/me", headers=bearer(student_token)).status_code == 401
    assert client.post(
        "/api/auth/login",
        json={
            "email": "active.student@example.com",
            "password": "Active-Student-Password-123",
        },
    ).status_code == 401


def test_role_change_preserves_profiles_with_academic_relationships(
    identity_context: tuple[TestClient, Engine],
) -> None:
    client, engine = identity_context
    seed_demo_data(engine)
    administrator = create_admin(engine)
    admin_token = login(client, administrator.email, "Admin-Test-Password-123")
    created = client.post(
        "/api/users",
        headers=bearer(admin_token),
        json={
            "email": "enrolled.student@example.com",
            "display_name": "Enrolled Student",
            "role": "student",
            "password": "Enrolled-Student-Password-123",
            "student_code": "ENROLLED-1",
        },
    )
    assert created.status_code == 201

    with Session(engine) as session, session.begin():
        course = session.scalar(select(Course))
        student = session.scalar(
            select(Student).where(Student.user_id == created.json()["id"])
        )
        assert course is not None and student is not None
        student_user_id = student.user_id
        student_id = student.id
        session.add(Enrollment(student_id=student.id, course_id=course.id))

    conflict = client.put(
        f"/api/users/{created.json()['id']}",
        headers=bearer(admin_token),
        json={
            "email": "enrolled.student@example.com",
            "display_name": "Changed Role",
            "role": "teacher",
        },
    )
    assert conflict.status_code == 409
    with Session(engine) as session:
        unchanged = session.get(User, student_user_id)
        preserved_profile = session.get(Student, student_id)
    assert unchanged is not None and unchanged.role == UserRole.STUDENT
    assert preserved_profile is not None


def test_sensitive_values_are_not_returned_or_logged(
    identity_context: tuple[TestClient, Engine],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, engine = identity_context
    administrator = create_admin(engine)
    caplog.clear()
    password = "Sensitive-Login-Password-123"
    response = client.post(
        "/api/auth/login",
        json={"email": administrator.email, "password": password},
    )
    assert response.status_code == 401
    assert password not in response.text
    assert password not in caplog.text
    assert administrator.password_hash not in caplog.text


def test_jwt_secret_must_come_from_external_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test_user:test_password@localhost/identity",
    )
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings.from_environment()
