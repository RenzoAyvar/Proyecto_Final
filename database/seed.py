from __future__ import annotations

import os
import secrets
from datetime import date
from decimal import Decimal
from uuid import UUID

from argon2 import PasswordHasher
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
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


_DEMO_IDS = {
    "admin": UUID("11111111-1111-4111-8111-111111111111"),
    "teacher_user": UUID("22222222-2222-4222-8222-222222222222"),
    "student_user": UUID("33333333-3333-4333-8333-333333333333"),
    "teacher": UUID("44444444-4444-4444-8444-444444444444"),
    "student": UUID("55555555-5555-4555-8555-555555555555"),
    "period": UUID("66666666-6666-4666-8666-666666666666"),
    "course": UUID("77777777-7777-4777-8777-777777777777"),
    "evaluation_one": UUID("88888888-8888-4888-8888-888888888881"),
    "evaluation_two": UUID("88888888-8888-4888-8888-888888888882"),
    "enrollment": UUID("99999999-9999-4999-8999-999999999999"),
    "grade_one": UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"),
    "grade_two": UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2"),
}


def seed_demo_data(engine: Engine) -> None:
    password_hasher = PasswordHasher()

    users = (
        {
            "id": _DEMO_IDS["admin"],
            "email": "admin.demo@example.invalid",
            "display_name": "Administración Demo",
            "role": UserRole.ADMIN,
        },
        {
            "id": _DEMO_IDS["teacher_user"],
            "email": "docente.demo@example.invalid",
            "display_name": "Docente Demo",
            "role": UserRole.TEACHER,
        },
        {
            "id": _DEMO_IDS["student_user"],
            "email": "estudiante.demo@example.invalid",
            "display_name": "Estudiante Demo",
            "role": UserRole.STUDENT,
        },
    )

    with Session(engine) as session, session.begin():
        for user in users:
            session.execute(
                insert(User)
                .values(
                    **user,
                    password_hash=password_hasher.hash(secrets.token_urlsafe(32)),
                )
                .on_conflict_do_nothing()
            )

        session.execute(
            insert(Student)
            .values(
                id=_DEMO_IDS["student"],
                user_id=_DEMO_IDS["student_user"],
                student_code="DEMO-0001",
                display_name="Estudiante Demo",
                email="estudiante.demo@example.invalid",
                is_demo=True,
                is_active=True,
            )
            .on_conflict_do_nothing()
        )
        session.execute(
            insert(Teacher)
            .values(
                id=_DEMO_IDS["teacher"],
                user_id=_DEMO_IDS["teacher_user"],
                display_name="Docente Demo",
                is_demo=True,
                is_active=True,
            )
            .on_conflict_do_nothing()
        )
        session.execute(
            insert(Period)
            .values(
                id=_DEMO_IDS["period"],
                code="DEMO-2026-1",
                name="Periodo demostrativo 2026-I",
                start_date=date(2026, 3, 1),
                end_date=date(2026, 7, 31),
            )
            .on_conflict_do_nothing()
        )
        session.execute(
            insert(Course)
            .values(
                id=_DEMO_IDS["course"],
                code="DEMO-CS101",
                name="Fundamentos de computación",
                period_id=_DEMO_IDS["period"],
                teacher_id=_DEMO_IDS["teacher"],
                is_active=True,
            )
            .on_conflict_do_nothing()
        )
        session.execute(
            insert(Evaluation)
            .values(
                [
                    {
                        "id": _DEMO_IDS["evaluation_one"],
                        "course_id": _DEMO_IDS["course"],
                        "period_id": _DEMO_IDS["period"],
                        "code": "DEMO-P1",
                        "name": "Práctica demostrativa",
                        "weight": Decimal("40.00"),
                        "is_mandatory": True,
                        "is_active": True,
                    },
                    {
                        "id": _DEMO_IDS["evaluation_two"],
                        "course_id": _DEMO_IDS["course"],
                        "period_id": _DEMO_IDS["period"],
                        "code": "DEMO-F1",
                        "name": "Evaluación final demostrativa",
                        "weight": Decimal("60.00"),
                        "is_mandatory": True,
                        "is_active": True,
                    },
                ]
            )
            .on_conflict_do_nothing()
        )
        session.execute(
            insert(Enrollment)
            .values(
                id=_DEMO_IDS["enrollment"],
                student_id=_DEMO_IDS["student"],
                course_id=_DEMO_IDS["course"],
                is_active=True,
            )
            .on_conflict_do_nothing()
        )
        session.execute(
            insert(Grade)
            .values(
                [
                    {
                        "id": _DEMO_IDS["grade_one"],
                        "enrollment_id": _DEMO_IDS["enrollment"],
                        "course_id": _DEMO_IDS["course"],
                        "evaluation_id": _DEMO_IDS["evaluation_one"],
                        "score": Decimal("15.50"),
                        "created_by": _DEMO_IDS["admin"],
                        "updated_by": _DEMO_IDS["admin"],
                    },
                    {
                        "id": _DEMO_IDS["grade_two"],
                        "enrollment_id": _DEMO_IDS["enrollment"],
                        "course_id": _DEMO_IDS["course"],
                        "evaluation_id": _DEMO_IDS["evaluation_two"],
                        "score": Decimal("18.00"),
                        "created_by": _DEMO_IDS["admin"],
                        "updated_by": _DEMO_IDS["admin"],
                    },
                ]
            )
            .on_conflict_do_nothing()
        )


def main() -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set to seed the demo database")

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        seed_demo_data(engine)
    finally:
        engine.dispose()

    print("Fictional EduTrack demo data is ready.")


if __name__ == "__main__":
    main()
