from __future__ import annotations

import os
import secrets
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from sqlalchemy import create_engine, delete, func, inspect, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

import database.domain_rules as domain_rules
from database.domain_rules import (
    EvaluationSpec,
    FinalAverageNotReadyError,
    assert_final_average_ready,
    replace_course_evaluations,
)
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
    with engine.connect() as connection:
        trigger_rows = connection.exec_driver_sql(
            """
            SELECT t.tgname, t.tgdeferrable, t.tginitdeferred
            FROM pg_catalog.pg_trigger AS t
            JOIN pg_catalog.pg_class AS c ON c.oid = t.tgrelid
            JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
            WHERE NOT t.tgisinternal
              AND (n.nspname, c.relname, t.tgname) IN (
                  ('identity', 'users', 'trg_users_profile_role'),
                  ('academic', 'students', 'trg_students_profile_role'),
                  ('academic', 'teachers', 'trg_teachers_profile_role'),
                  ('academic', 'evaluations', 'trg_evaluations_weight_total')
              )
            """
        ).all()
    assert {
        row.tgname: (row.tgdeferrable, row.tginitdeferred)
        for row in trigger_rows
    } == {
        "trg_users_profile_role": (True, True),
        "trg_students_profile_role": (True, True),
        "trg_teachers_profile_role": (True, True),
        "trg_evaluations_weight_total": (True, True),
    }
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

    invalid_student = {
        "id": uuid4(),
        "user_id": uuid4(),
        "student_code": f"INVALID-{uuid4().hex}",
        "display_name": "Estudiante sin usuario",
    }
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(insert(Student).values(**invalid_student))

    other_period_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(Period).values(
                id=other_period_id,
                code=f"TEST-{uuid4().hex}",
                name="Periodo de prueba",
                start_date=date(2026, 8, 1),
                end_date=date(2026, 12, 31),
            )
        )

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                insert(Evaluation).values(
                    id=uuid4(),
                    course_id=course.id,
                    period_id=other_period_id,
                    code=f"INVALID-{uuid4().hex}",
                    name="Evaluación de otro periodo",
                    weight=Decimal("100.00"),
                )
            )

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


def test_evaluation_weights_require_exact_total_and_updates_are_atomic(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    with Session(engine) as session:
        course = session.scalar(select(Course))
    assert course is not None

    valid_specs = (
        EvaluationSpec("DEMO-P1", "Práctica demostrativa", Decimal("50.00")),
        EvaluationSpec("DEMO-F1", "Evaluación final demostrativa", Decimal("50.00")),
    )
    replace_course_evaluations(engine, course.id, valid_specs)

    with Session(engine) as session:
        weights = {
            evaluation.code: evaluation.weight
            for evaluation in session.scalars(
                select(Evaluation).where(Evaluation.course_id == course.id)
            )
        }
    assert weights == {"DEMO-P1": Decimal("50.00"), "DEMO-F1": Decimal("50.00")}

    for invalid_weights in (
        (Decimal("40.00"), Decimal("40.00")),
        (Decimal("60.00"), Decimal("50.00")),
        (Decimal("101.00"),),
    ):
        invalid_specs = tuple(
            EvaluationSpec(f"INVALID-{index}", f"Invalid {index}", weight)
            for index, weight in enumerate(invalid_weights)
        )
        with pytest.raises(ValueError):
            replace_course_evaluations(engine, course.id, invalid_specs)

    with Session(engine) as session:
        unchanged = {
            evaluation.code: evaluation.weight
            for evaluation in session.scalars(
                select(Evaluation).where(Evaluation.course_id == course.id)
            )
        }
    assert unchanged == weights


def test_database_weight_trigger_allows_batch_update_and_rejects_partial_update(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    with Session(engine) as session:
        evaluations = {
            evaluation.code: evaluation
            for evaluation in session.scalars(select(Evaluation))
        }
    first = evaluations["DEMO-P1"]
    second = evaluations["DEMO-F1"]

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                update(Evaluation)
                .where(Evaluation.id == first.id)
                .values(weight=Decimal("50.00"))
            )

    with Session(engine) as session:
        unchanged_first = session.get(Evaluation, first.id)
        unchanged_second = session.get(Evaluation, second.id)
        assert unchanged_first is not None
        assert unchanged_second is not None
        assert unchanged_first.weight == Decimal("40.00")
        assert unchanged_second.weight == Decimal("60.00")

    with engine.begin() as connection:
        connection.execute(
            update(Evaluation)
            .where(Evaluation.id.in_([first.id, second.id]))
            .values(weight=Decimal("50.00"))
        )

    with Session(engine) as session:
        updated_first = session.get(Evaluation, first.id)
        updated_second = session.get(Evaluation, second.id)
        assert updated_first is not None
        assert updated_second is not None
        assert updated_first.weight == Decimal("50.00")
        assert updated_second.weight == Decimal("50.00")


def test_database_weight_trigger_validates_insert_delete_and_deactivation(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    with Session(engine) as session:
        course = session.scalar(select(Course))
    assert course is not None

    empty_course_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(Course).values(
                id=empty_course_id,
                code=f"TEST-{uuid4().hex}",
                name="Curso sin evaluaciones",
                period_id=course.period_id,
                teacher_id=course.teacher_id,
            )
        )

    for weights in ((Decimal("99.00"),), (Decimal("50.00"), Decimal("51.00"))):
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    insert(Evaluation).values(
                        [
                            {
                                "id": uuid4(),
                                "course_id": empty_course_id,
                                "period_id": course.period_id,
                                "code": f"TEST-{index}-{uuid4().hex}",
                                "name": f"Evaluación {index}",
                                "weight": weight,
                            }
                            for index, weight in enumerate(weights)
                        ]
                    )
                )

    first_id, second_id = uuid4(), uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(Evaluation).values(
                [
                    {
                        "id": first_id,
                        "course_id": empty_course_id,
                        "period_id": course.period_id,
                        "code": "TEST-ONE",
                        "name": "Primera evaluación",
                        "weight": Decimal("50.00"),
                    },
                    {
                        "id": second_id,
                        "course_id": empty_course_id,
                        "period_id": course.period_id,
                        "code": "TEST-TWO",
                        "name": "Segunda evaluación",
                        "weight": Decimal("50.00"),
                    },
                ]
            )
        )

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(delete(Evaluation).where(Evaluation.id == first_id))

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                update(Evaluation)
                .where(Evaluation.id == first_id)
                .values(is_active=False)
            )

    with Session(engine) as session:
        first = session.get(Evaluation, first_id)
        second = session.get(Evaluation, second_id)
        assert first is not None and first.is_active
        assert second is not None and second.is_active


def test_database_weight_trigger_validates_both_courses_when_evaluation_moves(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    with Session(engine) as session:
        reference_course = session.scalar(select(Course))
    assert reference_course is not None

    source_id, target_id = uuid4(), uuid4()
    source_first_id, source_second_id, target_evaluation_id = uuid4(), uuid4(), uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(Course).values(
                [
                    {
                        "id": source_id,
                        "code": f"SRC-{uuid4().hex}",
                        "name": "Curso origen",
                        "period_id": reference_course.period_id,
                        "teacher_id": reference_course.teacher_id,
                    },
                    {
                        "id": target_id,
                        "code": f"DST-{uuid4().hex}",
                        "name": "Curso destino",
                        "period_id": reference_course.period_id,
                        "teacher_id": reference_course.teacher_id,
                    },
                ]
            )
        )
        connection.execute(
            insert(Evaluation).values(
                [
                    {
                        "id": source_first_id,
                        "course_id": source_id,
                        "period_id": reference_course.period_id,
                        "code": "SOURCE-ONE",
                        "name": "Evaluación origen uno",
                        "weight": Decimal("40.00"),
                    },
                    {
                        "id": source_second_id,
                        "course_id": source_id,
                        "period_id": reference_course.period_id,
                        "code": "SOURCE-TWO",
                        "name": "Evaluación origen dos",
                        "weight": Decimal("60.00"),
                    },
                    {
                        "id": target_evaluation_id,
                        "course_id": target_id,
                        "period_id": reference_course.period_id,
                        "code": "TARGET-ONE",
                        "name": "Evaluación destino",
                        "weight": Decimal("100.00"),
                    },
                ]
            )
        )

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                update(Evaluation)
                .where(Evaluation.id == source_first_id)
                .values(course_id=target_id)
            )

    with engine.begin() as connection:
        connection.execute(
            update(Evaluation)
            .where(Evaluation.id == source_first_id)
            .values(course_id=target_id)
        )
        connection.execute(
            update(Evaluation)
            .where(Evaluation.id == source_second_id)
            .values(weight=Decimal("100.00"))
        )
        connection.execute(
            update(Evaluation)
            .where(Evaluation.id == target_evaluation_id)
            .values(weight=Decimal("60.00"))
        )

    with Session(engine) as session:
        source_total = session.scalar(
            select(func.sum(Evaluation.weight)).where(
                Evaluation.course_id == source_id,
                Evaluation.is_active.is_(True),
            )
        )
        target_total = session.scalar(
            select(func.sum(Evaluation.weight)).where(
                Evaluation.course_id == target_id,
                Evaluation.is_active.is_(True),
            )
        )
    assert source_total == Decimal("100.00")
    assert target_total == Decimal("100.00")


def test_database_weight_trigger_serializes_repeatable_read_transactions(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    with Session(engine) as session:
        reference_course = session.scalar(select(Course))
    assert reference_course is not None

    course_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(Course).values(
                id=course_id,
                code=f"RACE-{uuid4().hex}",
                name="Curso concurrente",
                period_id=reference_course.period_id,
                teacher_id=reference_course.teacher_id,
            )
        )

    barrier = Barrier(2)

    def insert_full_weight_evaluation(code: str) -> str:
        with engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as connection:
            transaction = connection.begin()
            try:
                connection.execute(
                    select(func.count()).select_from(Evaluation).where(
                        Evaluation.course_id == course_id
                    )
                )
                barrier.wait(timeout=10)
                connection.execute(
                    insert(Evaluation).values(
                        id=uuid4(),
                        course_id=course_id,
                        period_id=reference_course.period_id,
                        code=code,
                        name=code,
                        weight=Decimal("100.00"),
                    )
                )
                transaction.commit()
                return "committed"
            except DBAPIError as error:
                if transaction.is_active:
                    transaction.rollback()
                if getattr(error.orig, "sqlstate", None) == "40001":
                    return "serialization_failure"
                raise

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(insert_full_weight_evaluation, f"RACE-{index}")
            for index in range(2)
        ]
        outcomes = [future.result(timeout=20) for future in futures]

    assert sorted(outcomes) == ["committed", "serialization_failure"]
    with Session(engine) as session:
        total = session.scalar(
            select(func.sum(Evaluation.weight)).where(
                Evaluation.course_id == course_id,
                Evaluation.is_active.is_(True),
            )
        )
    assert total == Decimal("100.00")


def test_database_weight_trigger_serializes_opposing_multi_course_transactions(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    with Session(engine) as session:
        reference_course = session.scalar(select(Course))
    assert reference_course is not None

    course_a, course_b = uuid4(), uuid4()
    evaluation_ids = {
        f"{course}{index}": uuid4()
        for course in ("A", "B")
        for index in range(1, 6)
    }
    with engine.begin() as connection:
        connection.execute(
            insert(Course).values(
                [
                    {
                        "id": course_a,
                        "code": f"LOCK-A-{uuid4().hex}",
                        "name": "Curso A",
                        "period_id": reference_course.period_id,
                        "teacher_id": reference_course.teacher_id,
                    },
                    {
                        "id": course_b,
                        "code": f"LOCK-B-{uuid4().hex}",
                        "name": "Curso B",
                        "period_id": reference_course.period_id,
                        "teacher_id": reference_course.teacher_id,
                    },
                ]
            )
        )
        connection.execute(
            insert(Evaluation).values(
                [
                    {
                        "id": evaluation_ids[f"{course}{index}"],
                        "course_id": course_id,
                        "period_id": reference_course.period_id,
                        "code": f"{course}{index}",
                        "name": f"Evaluación {course}{index}",
                        "weight": Decimal("20.00"),
                    }
                    for course, course_id in (("A", course_a), ("B", course_b))
                    for index in range(1, 6)
                ]
            )
        )

    barrier = Barrier(2)

    def move_evaluations(direction: str) -> str:
        if direction == "AtoB":
            operations = (
                (evaluation_ids["A1"], {"course_id": course_b}),
                (evaluation_ids["A2"], {"weight": Decimal("40.00")}),
                (evaluation_ids["B2"], {"weight": Decimal("0.00")}),
            )
        else:
            operations = (
                (evaluation_ids["B1"], {"course_id": course_a}),
                (evaluation_ids["B3"], {"weight": Decimal("40.00")}),
                (evaluation_ids["A3"], {"weight": Decimal("0.00")}),
            )

        with engine.begin() as connection:
            barrier.wait(timeout=10)
            for evaluation_id, values in operations:
                connection.execute(
                    update(Evaluation)
                    .where(Evaluation.id == evaluation_id)
                    .values(**values)
                )
        return "committed"

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(move_evaluations, direction)
            for direction in ("AtoB", "BtoA")
        ]
        outcomes = [future.result(timeout=30) for future in futures]

    assert outcomes == ["committed", "committed"]
    with Session(engine) as session:
        totals = {
            course_id: session.scalar(
                select(func.sum(Evaluation.weight)).where(
                    Evaluation.course_id == course_id,
                    Evaluation.is_active.is_(True),
                )
            )
            for course_id in (course_a, course_b)
        }
        moved_courses = {
            evaluation_id: session.scalar(
                select(Evaluation.course_id).where(Evaluation.id == evaluation_id)
            )
            for evaluation_id in (evaluation_ids["A1"], evaluation_ids["B1"])
        }
    assert totals == {
        course_a: Decimal("100.00"),
        course_b: Decimal("100.00"),
    }
    assert moved_courses == {
        evaluation_ids["A1"]: course_b,
        evaluation_ids["B1"]: course_a,
    }


@pytest.mark.parametrize("sqlstate", ("40P01", "40001"))
def test_course_evaluation_replacement_retries_transient_postgres_errors(
    migrated_database: tuple[Engine, Config],
    monkeypatch: pytest.MonkeyPatch,
    sqlstate: str,
) -> None:
    engine, _ = migrated_database
    attempts = 0
    delays: list[float] = []
    course_id = uuid4()
    specs = (EvaluationSpec("RETRY", "Reintento", Decimal("100.00")),)
    received: list[tuple[Engine, UUID, tuple[EvaluationSpec, ...]]] = []

    class PostgresFailure(Exception):
        def __init__(self, state: str) -> None:
            super().__init__(state)
            self.sqlstate = state

    error = DBAPIError("forced transient error", {}, PostgresFailure(sqlstate))

    def fail_twice(
        _engine: Engine,
        _course_id: UUID,
        _specs: Sequence[EvaluationSpec],
    ) -> None:
        nonlocal attempts
        attempts += 1
        received.append((_engine, _course_id, tuple(_specs)))
        if attempts < 3:
            raise error

    monkeypatch.setattr(domain_rules, "_replace_course_evaluations_once", fail_twice)
    monkeypatch.setattr(domain_rules.time, "sleep", delays.append)

    replace_course_evaluations(
        engine,
        course_id,
        specs,
        max_attempts=3,
        retry_delay_seconds=0.01,
    )

    assert attempts == 3
    assert delays == [0.01, 0.02]
    assert received == [(engine, course_id, specs)] * 3


def test_course_evaluation_replacement_propagates_exhausted_retry_error(
    migrated_database: tuple[Engine, Config],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, _ = migrated_database
    attempts = 0
    course_id = uuid4()
    specs = (EvaluationSpec("RETRY", "Reintento", Decimal("100.00")),)
    received: list[tuple[Engine, UUID, tuple[EvaluationSpec, ...]]] = []

    class PostgresFailure(Exception):
        sqlstate = "40P01"

    error = DBAPIError("forced deadlock", {}, PostgresFailure())

    def always_fail(
        _engine: Engine,
        _course_id: UUID,
        _specs: Sequence[EvaluationSpec],
    ) -> None:
        nonlocal attempts
        attempts += 1
        received.append((_engine, _course_id, tuple(_specs)))
        raise error

    monkeypatch.setattr(domain_rules, "_replace_course_evaluations_once", always_fail)
    with pytest.raises(DBAPIError) as raised:
        replace_course_evaluations(
            engine,
            course_id,
            specs,
            max_attempts=2,
            retry_delay_seconds=0,
        )

    assert raised.value is error
    assert attempts == 2
    assert received == [(engine, course_id, specs)] * 2


def test_course_evaluation_replacement_does_not_retry_other_database_errors(
    migrated_database: tuple[Engine, Config],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, _ = migrated_database
    attempts = 0
    course_id = uuid4()
    specs = (EvaluationSpec("RETRY", "Reintento", Decimal("100.00")),)
    received: list[tuple[Engine, UUID, tuple[EvaluationSpec, ...]]] = []

    class PostgresFailure(Exception):
        sqlstate = "23514"

    error = DBAPIError("forced check violation", {}, PostgresFailure())

    def fail_once(
        _engine: Engine,
        _course_id: UUID,
        _specs: Sequence[EvaluationSpec],
    ) -> None:
        nonlocal attempts
        attempts += 1
        received.append((_engine, _course_id, tuple(_specs)))
        raise error

    monkeypatch.setattr(domain_rules, "_replace_course_evaluations_once", fail_once)
    with pytest.raises(DBAPIError) as raised:
        replace_course_evaluations(
            engine,
            course_id,
            specs,
            max_attempts=3,
            retry_delay_seconds=0,
        )

    assert raised.value is error
    assert attempts == 1
    assert received == [(engine, course_id, specs)]


@pytest.mark.parametrize("sqlstate", ("40P01", "40001"))
def test_course_evaluation_replacement_retries_postgres_commit_conflicts(
    migrated_database: tuple[Engine, Config],
    sqlstate: str,
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    with Session(engine) as session:
        course = session.scalar(select(Course))
    assert course is not None

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE SEQUENCE academic.test_transient_error_sequence"
        )
        connection.exec_driver_sql(
            f"""
            CREATE FUNCTION academic.raise_transient_error_once()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF nextval('academic.test_transient_error_sequence') = 1 THEN
                    RAISE EXCEPTION 'injected PostgreSQL retry test error'
                        USING ERRCODE = '{sqlstate}';
                END IF;
                RETURN NULL;
            END;
            $$
            """
        )
        connection.exec_driver_sql(
            """
            CREATE CONSTRAINT TRIGGER zz_test_transient_error_once
            AFTER UPDATE ON academic.evaluations
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW
            EXECUTE FUNCTION academic.raise_transient_error_once()
            """
        )

    replace_course_evaluations(
        engine,
        course.id,
        (
            EvaluationSpec("DEMO-P1", "Práctica actualizada", Decimal("45.00")),
            EvaluationSpec("DEMO-F1", "Final actualizado", Decimal("55.00")),
        ),
        max_attempts=2,
        retry_delay_seconds=0,
    )

    with Session(engine) as session:
        weights = {
            evaluation.code: evaluation.weight
            for evaluation in session.scalars(
                select(Evaluation).where(Evaluation.course_id == course.id)
            )
        }
        error_count = session.connection().exec_driver_sql(
            "SELECT last_value FROM academic.test_transient_error_sequence"
        ).scalar_one()

    assert weights == {
        "DEMO-P1": Decimal("45.00"),
        "DEMO-F1": Decimal("55.00"),
    }
    assert error_count == 3


def _new_user(role: UserRole, password_hash: str) -> dict[str, object]:
    return {
        "id": uuid4(),
        "email": f"{uuid4().hex}@example.invalid",
        "display_name": "Usuario de prueba",
        "password_hash": password_hash,
        "role": role,
    }


def test_admin_does_not_require_academic_profile(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    password_hash = PasswordHasher().hash(secrets.token_urlsafe(32))
    user = _new_user(UserRole.ADMIN, password_hash)

    with engine.begin() as connection:
        connection.execute(insert(User).values(**user))

    with Session(engine) as session:
        assert session.scalar(
            select(func.count()).select_from(Student).where(Student.user_id == user["id"])
        ) == 0
        assert session.scalar(
            select(func.count()).select_from(Teacher).where(Teacher.user_id == user["id"])
        ) == 0


@pytest.mark.parametrize(
    ("role", "profiles"),
    (
        (UserRole.TEACHER, ()),
        (UserRole.TEACHER, ("student",)),
        (UserRole.STUDENT, ()),
        (UserRole.STUDENT, ("teacher",)),
        (UserRole.TEACHER, ("teacher", "student")),
        (UserRole.ADMIN, ("student",)),
    ),
)
def test_role_profile_mismatches_are_rejected(
    migrated_database: tuple[Engine, Config],
    role: UserRole,
    profiles: tuple[str, ...],
) -> None:
    engine, _ = migrated_database
    password_hash = PasswordHasher().hash(secrets.token_urlsafe(32))
    user = _new_user(role, password_hash)

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(insert(User).values(**user))
            for profile in profiles:
                if profile == "student":
                    connection.execute(
                        insert(Student).values(
                            user_id=user["id"],
                            student_code=f"TEST-{uuid4().hex}",
                            display_name="Estudiante de prueba",
                        )
                    )
                else:
                    connection.execute(
                        insert(Teacher).values(
                            user_id=user["id"],
                            display_name="Docente de prueba",
                        )
                    )


def test_user_and_profile_updates_are_validated_at_transaction_end(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    test_user = _new_user(
        UserRole.TEACHER,
        PasswordHasher().hash(secrets.token_urlsafe(32)),
    )
    with engine.begin() as connection:
        connection.execute(insert(User).values(**test_user))
        connection.execute(
            insert(Teacher).values(
                user_id=test_user["id"],
                display_name="Docente de prueba",
            )
        )

    with Session(engine) as session:
        teacher = session.scalar(
            select(Teacher).where(Teacher.user_id == test_user["id"])
        )
        admin = session.scalar(select(User).where(User.role == UserRole.ADMIN))
    assert teacher is not None
    assert admin is not None
    teacher_user_id = teacher.user_id

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                update(User)
                .where(User.id == teacher_user_id)
                .values(role=UserRole.ADMIN)
            )

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                update(Teacher)
                .where(Teacher.id == teacher.id)
                .values(user_id=admin.id)
            )

    with engine.begin() as connection:
        connection.execute(
            update(User)
            .where(User.id == teacher_user_id)
            .values(role=UserRole.ADMIN)
        )
        connection.execute(delete(Teacher).where(Teacher.id == teacher.id))

    with engine.begin() as connection:
        connection.execute(
            update(User)
            .where(User.id == teacher_user_id)
            .values(role=UserRole.TEACHER)
        )
        connection.execute(
            insert(Teacher).values(
                user_id=teacher_user_id,
                display_name="Docente de reemplazo",
            )
        )


def test_final_average_requires_configuration_and_mandatory_grades(
    migrated_database: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_database
    seed_demo_data(engine)
    with Session(engine) as session, session.begin():
        student = session.scalar(select(Student))
        teacher = session.scalar(select(Teacher))
        period = session.scalar(select(Period))
        admin = session.scalar(select(User).where(User.role == UserRole.ADMIN))
        assert student is not None
        assert teacher is not None
        assert period is not None
        assert admin is not None

        course = Course(
            code=f"TEST-{uuid4().hex}",
            name="Curso de prueba",
            period_id=period.id,
            teacher_id=teacher.id,
        )
        session.add(course)
        session.flush()
        enrollment = Enrollment(student_id=student.id, course_id=course.id)
        session.add(enrollment)
        session.flush()
        course_id = course.id
        enrollment_id = enrollment.id
        admin_id = admin.id

    with Session(engine) as session, session.begin():
        with pytest.raises(FinalAverageNotReadyError, match="configuration"):
            assert_final_average_ready(session, enrollment_id)

    replace_course_evaluations(
        engine,
        course_id,
        (
            EvaluationSpec("MANDATORY", "Evaluación obligatoria", Decimal("70.00")),
            EvaluationSpec(
                "OPTIONAL",
                "Evaluación opcional",
                Decimal("30.00"),
                is_mandatory=False,
            ),
        ),
    )

    with Session(engine) as session, session.begin():
        with pytest.raises(FinalAverageNotReadyError, match="Mandatory evaluations"):
            assert_final_average_ready(session, enrollment_id)

    with Session(engine) as session, session.begin():
        mandatory = session.scalar(
            select(Evaluation).where(
                Evaluation.course_id == course_id,
                Evaluation.code == "MANDATORY",
            )
        )
        assert mandatory is not None
        session.add(
            Grade(
                enrollment_id=enrollment_id,
                course_id=course_id,
                evaluation_id=mandatory.id,
                score=Decimal("15.00"),
                created_by=admin_id,
                updated_by=admin_id,
            )
        )
        session.flush()
        assert_final_average_ready(session, enrollment_id)
