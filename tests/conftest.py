from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from database.models import (
    Course,
    Enrollment,
    Evaluation,
    Grade,
    Period,
    Student,
    Teacher,
    User,
    UserRole,
)
from services.academic.app.main import app as academic_app
from services.analytics.app.main import app as analytics_app
from services.identity.app.settings import JWT_AUDIENCE, JWT_ISSUER

JWT_SECRET = "edutrack-integration-test-secret-32-bytes-minimum"


@dataclass
class ServiceContext:
    academic: TestClient
    analytics: TestClient
    engine: Engine
    admin_id: UUID
    teacher_id: UUID
    other_teacher_id: UUID
    student_id: UUID
    period_id: UUID
    other_period_id: UUID
    course_id: UUID
    other_course_id: UUID
    enrollment_id: UUID
    evaluation_id: UUID
    grade_id: UUID
    admin_headers: dict[str, str]
    teacher_headers: dict[str, str]
    other_teacher_headers: dict[str, str]
    student_headers: dict[str, str]


@pytest.fixture(scope="session")
def isolated_database_url() -> Iterator[str]:
    admin_url_value = os.environ.get("TEST_DATABASE_ADMIN_URL")
    if not admin_url_value:
        pytest.skip("Set TEST_DATABASE_ADMIN_URL to run isolated PostgreSQL integration tests")

    admin_url = make_url(admin_url_value)
    database_name = f"edutrack_api_test_{uuid4().hex}"
    admin_engine = create_engine(admin_url)
    database_engine: Engine | None = None
    created = False
    try:
        with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(f'CREATE DATABASE "{database_name}"')
            created = True
        test_url = admin_url.set(database=database_name)
        database_url = test_url.render_as_string(hide_password=False)
        config = Config(str(Path(__file__).parents[1] / "database" / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
        command.upgrade(config, "head")
        database_engine = create_engine(test_url, pool_pre_ping=True)
        yield database_url
    finally:
        if database_engine is not None:
            database_engine.dispose()
        if created:
            with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.exec_driver_sql(f'DROP DATABASE "{database_name}" WITH (FORCE)')
        admin_engine.dispose()


@pytest.fixture
def service_context(
    isolated_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[ServiceContext]:
    monkeypatch.setenv("DATABASE_URL", isolated_database_url)
    monkeypatch.setenv("JWT_SECRET", JWT_SECRET)
    engine = create_engine(isolated_database_url, pool_pre_ping=True)

    admin_id, teacher_id, other_teacher_id, student_user_id, other_student_user_id = (uuid4() for _ in range(5))
    student_id, other_student_id, period_id, other_period_id = (uuid4() for _ in range(4))
    course_id, other_course_id = uuid4(), uuid4()
    enrollment_id, other_enrollment_id = uuid4(), uuid4()
    evaluation_id, other_evaluation_id = uuid4(), uuid4()
    grade_id, other_grade_id = uuid4(), uuid4()
    test_suffix = uuid4().hex

    with Session(engine) as session, session.begin():
        admin = User(
            id=admin_id,
            email=f"admin-{test_suffix}@example.invalid",
            display_name="Test Admin",
            password_hash="unused",
            role=UserRole.ADMIN,
        )
        teacher_user = User(
            id=teacher_id,
            email=f"teacher-{test_suffix}@example.invalid",
            display_name="Assigned Teacher",
            password_hash="unused",
            role=UserRole.TEACHER,
        )
        other_teacher_user = User(
            id=other_teacher_id,
            email=f"other-teacher-{test_suffix}@example.invalid",
            display_name="Other Teacher",
            password_hash="unused",
            role=UserRole.TEACHER,
        )
        student_user = User(
            id=student_user_id,
            email=f"student-{test_suffix}@example.invalid",
            display_name="Test Student",
            password_hash="unused",
            role=UserRole.STUDENT,
        )
        other_student_user = User(
            id=other_student_user_id,
            email=f"other-student-{test_suffix}@example.invalid",
            display_name="Other Student",
            password_hash="unused",
            role=UserRole.STUDENT,
        )
        period = Period(
            id=period_id,
            code=f"TEST-{test_suffix}-1",
            name="Test Period One",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 6, 30),
        )
        other_period = Period(
            id=other_period_id,
            code=f"TEST-{test_suffix}-2",
            name="Test Period Two",
            start_date=date(2026, 7, 1),
            end_date=date(2026, 12, 31),
        )
        session.add_all(
            [
                admin,
                teacher_user,
                other_teacher_user,
                student_user,
                other_student_user,
                Teacher(id=teacher_id, user_id=teacher_id, display_name="Assigned Teacher"),
                Teacher(id=other_teacher_id, user_id=other_teacher_id, display_name="Other Teacher"),
                Student(
                    id=student_id,
                    user_id=student_user_id,
                    student_code=f"ST-{test_suffix}",
                    display_name="Test Student",
                    email=student_user.email,
                    is_demo=False,
                ),
                Student(
                    id=other_student_id,
                    user_id=other_student_user_id,
                    student_code=f"OST-{test_suffix}",
                    display_name="Other Student",
                    email=other_student_user.email,
                    is_demo=False,
                ),
                period,
                other_period,
                Course(
                    id=course_id,
                    code=f"C-{test_suffix}-1",
                    name="Owned Course",
                    period_id=period_id,
                    teacher_id=teacher_id,
                ),
                Course(
                    id=other_course_id,
                    code=f"C-{test_suffix}-2",
                    name="Other Course",
                    period_id=other_period_id,
                    teacher_id=other_teacher_id,
                ),
                Evaluation(
                    id=evaluation_id,
                    course_id=course_id,
                    period_id=period_id,
                    code=f"E-{test_suffix}-1",
                    name="Owned Evaluation",
                    weight=100,
                ),
                Evaluation(
                    id=other_evaluation_id,
                    course_id=other_course_id,
                    period_id=other_period_id,
                    code=f"E-{test_suffix}-2",
                    name="Other Evaluation",
                    weight=100,
                ),
                Enrollment(id=enrollment_id, student_id=student_id, course_id=course_id),
                Enrollment(id=other_enrollment_id, student_id=other_student_id, course_id=other_course_id),
            ]
        )
        session.flush()
        session.add_all(
            [
                Grade(
                    id=grade_id,
                    enrollment_id=enrollment_id,
                    course_id=course_id,
                    evaluation_id=evaluation_id,
                    score=15,
                    created_by=admin_id,
                    updated_by=admin_id,
                ),
                Grade(
                    id=other_grade_id,
                    enrollment_id=other_enrollment_id,
                    course_id=other_course_id,
                    evaluation_id=other_evaluation_id,
                    score=8,
                    created_by=admin_id,
                    updated_by=admin_id,
                ),
            ]
        )

    def token(user_id: UUID, role: UserRole, *, expired: bool = False) -> str:
        now = datetime.now(timezone.utc)
        iat = now - timedelta(minutes=31) if expired else now
        exp = now - timedelta(minutes=1) if expired else now + timedelta(minutes=30)
        return jwt.encode(
            {
                "sub": str(user_id),
                "role": role.value,
                "iss": JWT_ISSUER,
                "aud": JWT_AUDIENCE,
                "iat": iat,
                "exp": exp,
            },
            JWT_SECRET,
            algorithm="HS256",
        )

    with TestClient(academic_app) as academic, TestClient(analytics_app) as analytics:
        yield ServiceContext(
            academic=academic,
            analytics=analytics,
            engine=engine,
            admin_id=admin_id,
            teacher_id=teacher_id,
            other_teacher_id=other_teacher_id,
            student_id=student_id,
            period_id=period_id,
            other_period_id=other_period_id,
            course_id=course_id,
            other_course_id=other_course_id,
            enrollment_id=enrollment_id,
            evaluation_id=evaluation_id,
            grade_id=grade_id,
            admin_headers={"Authorization": f"Bearer {token(admin_id, UserRole.ADMIN)}"},
            teacher_headers={"Authorization": f"Bearer {token(teacher_id, UserRole.TEACHER)}"},
            other_teacher_headers={"Authorization": f"Bearer {token(other_teacher_id, UserRole.TEACHER)}"},
            student_headers={"Authorization": f"Bearer {token(student_user_id, UserRole.STUDENT)}"},
        )
    engine.dispose()
