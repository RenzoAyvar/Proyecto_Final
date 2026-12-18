from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import IntegrityError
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
from database.seed import seed_demo_data


@pytest.fixture
def migrated_database(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[Engine, Config]]:
    admin_url_value = os.environ.get("TEST_DATABASE_ADMIN_URL")
    if not admin_url_value:
        pytest.skip("Set TEST_DATABASE_ADMIN_URL to run PostgreSQL migration tests")

    admin_url = make_url(admin_url_value)
    database_name = f"edutrack_test_{uuid4().hex}"
    admin_engine = create_engine(admin_url)
    database_engine: Engine | None = None
    created = False

    try:
        with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(f'CREATE DATABASE "{database_name}"')
            created = True

        test_url = admin_url.set(database=database_name)
        database_url = test_url.render_as_string(hide_password=False)
        monkeypatch.setenv("DATABASE_URL", database_url)

        config = Config(str(Path(__file__).parents[1] / "database" / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
        command.upgrade(config, "head")

        database_engine = create_engine(test_url, pool_pre_ping=True)
        yield database_engine, config
    finally:
        if database_engine is not None:
            database_engine.dispose()
        if created:
            with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.exec_driver_sql(f'DROP DATABASE "{database_name}" WITH (FORCE)')
        admin_engine.dispose()


def test_initial_migration_round_trips_and_matches_models(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, config = migrated_database
    inspector = inspect(engine)

    assert {"identity", "academic", "analytics"} <= set(inspector.get_schema_names())
    assert "users" in inspector.get_table_names(schema="identity")
    assert {
        "students",
        "teachers",
        "periods",
        "courses",
        "evaluations",
        "enrollments",
        "grades",
    } <= set(inspector.get_table_names(schema="academic"))
    command.check(config)

    command.downgrade(config, "base")
    inspector = inspect(engine)
    assert inspector.get_table_names(schema="identity") == []
    assert inspector.get_table_names(schema="academic") == []

    command.upgrade(config, "head")
    inspector = inspect(engine)
    assert "users" in inspector.get_table_names(schema="identity")
    assert "grades" in inspector.get_table_names(schema="academic")


def test_demo_seed_is_idempotent_and_uses_fictional_data(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)

    with Session(engine) as session:
        user_hashes = {
            user.email: user.password_hash
            for user in session.scalars(select(User)).all()
        }
        assert len(user_hashes) == 3
        assert all(email.endswith("@example.invalid") for email in user_hashes)
        assert all(password_hash.startswith("$argon2id$") for password_hash in user_hashes.values())

        expected_counts = {
            User: 3,
            Student: 1,
            Teacher: 1,
            Period: 1,
            Course: 1,
            Evaluation: 2,
            Enrollment: 1,
            Grade: 2,
        }
        counts = {
            model: session.scalar(select(func.count()).select_from(model))
            for model in expected_counts
        }
        assert counts == expected_counts

    seed_demo_data(engine)

    with Session(engine) as session:
        repeated_hashes = {
            user.email: user.password_hash
            for user in session.scalars(select(User)).all()
        }
        repeated_counts = {
            model: session.scalar(select(func.count()).select_from(model))
            for model in expected_counts
        }

    assert repeated_hashes == user_hashes
    assert repeated_counts == expected_counts


def test_database_constraints_reject_invalid_academic_records(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)

    with Session(engine) as session:
        enrollment = session.scalar(select(Enrollment))
        evaluation = session.scalar(select(Evaluation))
        admin = session.scalar(select(User).where(User.role == UserRole.ADMIN))
        course = session.scalar(select(Course))

    assert enrollment is not None
    assert evaluation is not None
    assert admin is not None
    assert course is not None

    invalid_grade = {
        "id": uuid4(),
        "enrollment_id": enrollment.id,
        "course_id": course.id,
        "evaluation_id": evaluation.id,
        "score": 20.01,
        "created_by": admin.id,
        "updated_by": admin.id,
    }
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(insert(Grade).values(**invalid_grade))

    duplicate_grade = {
        **invalid_grade,
        "id": uuid4(),
        "score": 10.00,
    }
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(insert(Grade).values(**duplicate_grade))

    invalid_period = {
        "id": uuid4(),
        "code": f"INVALID-{uuid4().hex}",
        "name": "Invalid date range",
        "start_date": date(2026, 7, 31),
        "end_date": date(2026, 3, 1),
    }
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(insert(Period).values(**invalid_period))

    other_course_id = uuid4()
    other_evaluation_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(Course).values(
                id=other_course_id,
                code="DEMO-CS102",
                name="Segundo curso ficticio",
                period_id=course.period_id,
                teacher_id=course.teacher_id,
            )
        )
        connection.execute(
            insert(Evaluation).values(
                id=other_evaluation_id,
                course_id=other_course_id,
                period_id=course.period_id,
                code="DEMO-X1",
                name="Evaluación de otro curso",
                weight=100.00,
            )
        )

    inconsistent_grade = {
        **duplicate_grade,
        "id": uuid4(),
        "evaluation_id": other_evaluation_id,
    }
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(insert(Grade).values(**inconsistent_grade))
