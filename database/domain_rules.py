from __future__ import annotations

import math
import time
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from database.models import Course, Enrollment, Evaluation, Grade

MAX_RETRY_ATTEMPTS = 5


class FinalAverageNotReadyError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class EvaluationSpec:
    code: str
    name: str
    weight: Decimal
    is_mandatory: bool = True


def replace_course_evaluations(
    engine: Engine,
    course_id: UUID,
    evaluations: Sequence[EvaluationSpec],
    *,
    max_attempts: int = 3,
    retry_delay_seconds: float = 0.05,
) -> None:
    """Replace evaluations atomically, retrying only transient PostgreSQL conflicts."""
    if not 1 <= max_attempts <= MAX_RETRY_ATTEMPTS:
        raise ValueError(f"max_attempts must be between 1 and {MAX_RETRY_ATTEMPTS}")
    if not math.isfinite(retry_delay_seconds) or retry_delay_seconds < 0:
        raise ValueError("retry_delay_seconds must be finite and non-negative")

    specs = tuple(evaluations)
    for attempt in range(max_attempts):
        try:
            _replace_course_evaluations_once(engine, course_id, specs)
            return
        except DBAPIError as error:
            sqlstate = getattr(error.orig, "sqlstate", None) or getattr(
                error.orig, "pgcode", None
            )
            if sqlstate not in {"40P01", "40001"} or attempt + 1 == max_attempts:
                raise
            time.sleep(retry_delay_seconds * (attempt + 1))


def _replace_course_evaluations_once(
    engine: Engine,
    course_id: UUID,
    specs: Sequence[EvaluationSpec],
) -> None:
    with Session(engine) as session, session.begin():
        course = session.scalar(
            select(Course)
            .where(Course.id == course_id)
            .with_for_update(key_share=True)
        )
        if course is None:
            raise LookupError(f"Course {course_id} does not exist")

        if not specs:
            raise ValueError("A configured course must have at least one active evaluation")
        if len({spec.code for spec in specs}) != len(specs):
            raise ValueError("Evaluation codes must be unique within a course")

        total = Decimal("0.00")
        for spec in specs:
            if not isinstance(spec.weight, Decimal) or not spec.weight.is_finite():
                raise ValueError("Evaluation weights must be finite Decimal values")
            if spec.weight < 0 or spec.weight > 100:
                raise ValueError("Each evaluation weight must be between 0.00 and 100.00")
            try:
                normalized = spec.weight.quantize(Decimal("0.01"))
            except InvalidOperation as error:
                raise ValueError("Evaluation weights must fit NUMERIC(5,2)") from error
            if normalized != spec.weight:
                raise ValueError("Evaluation weights may have at most two decimal places")
            total += normalized

        if total != Decimal("100.00"):
            raise ValueError("Active evaluation weights must total exactly 100.00")

        existing = session.scalars(
            select(Evaluation)
            .where(
                Evaluation.course_id == course.id,
                Evaluation.period_id == course.period_id,
            )
            .with_for_update()
        ).all()
        by_code = {evaluation.code: evaluation for evaluation in existing}
        requested_codes = {spec.code for spec in specs}

        for evaluation in existing:
            if evaluation.code not in requested_codes:
                evaluation.is_active = False

        for spec in specs:
            evaluation = by_code.get(spec.code)
            if evaluation is None:
                session.add(
                    Evaluation(
                        course_id=course.id,
                        period_id=course.period_id,
                        code=spec.code,
                        name=spec.name,
                        weight=spec.weight,
                        is_mandatory=spec.is_mandatory,
                        is_active=True,
                    )
                )
            else:
                evaluation.name = spec.name
                evaluation.weight = spec.weight
                evaluation.is_mandatory = spec.is_mandatory
                evaluation.is_active = True


def assert_final_average_ready(session: Session, enrollment_id: UUID) -> None:
    """Check readiness while holding the course lock in the caller's transaction."""
    if not session.in_transaction():
        raise RuntimeError("Final-average readiness must be checked inside a transaction")

    course = session.scalar(
        select(Course)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .where(Enrollment.id == enrollment_id)
        .with_for_update(key_share=True)
    )
    if course is None:
        raise LookupError(f"Enrollment {enrollment_id} does not exist")

    evaluations = session.scalars(
        select(Evaluation).where(
            Evaluation.course_id == course.id,
            Evaluation.period_id == course.period_id,
            Evaluation.is_active.is_(True),
        )
    ).all()
    if not evaluations or sum(
        (evaluation.weight for evaluation in evaluations), Decimal("0.00")
    ) != Decimal("100.00"):
        raise FinalAverageNotReadyError(
            "The active evaluation configuration must total exactly 100.00"
        )

    graded_evaluation_ids = set(
        session.scalars(
            select(Grade.evaluation_id).where(Grade.enrollment_id == enrollment_id)
        ).all()
    )
    missing_mandatory = [
        evaluation.code
        for evaluation in evaluations
        if evaluation.is_mandatory and evaluation.id not in graded_evaluation_ids
    ]
    if missing_mandatory:
        raise FinalAverageNotReadyError(
            "Mandatory evaluations are missing grades: " + ", ".join(missing_mandatory)
        )
