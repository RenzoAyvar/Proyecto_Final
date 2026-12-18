from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Course, Grade, Period, Student


def test_academic_authentication_roles_and_claim_integrity(service_context) -> None:
    context = service_context
    for path in (
        "/api/periods",
        "/api/courses",
        "/api/students",
        f"/api/students/{context.student_id}",
        "/api/teachers",
        "/api/enrollments",
        "/api/evaluations",
        "/api/grades",
    ):
        assert context.academic.get(path).status_code == 401
    assert context.academic.get("/api/students", headers=context.student_headers).status_code == 403
    for path in (
        "/api/periods",
        "/api/courses",
        "/api/students",
        "/api/teachers",
        "/api/enrollments",
        "/api/evaluations",
        "/api/grades",
    ):
        assert context.academic.post(path, json={}).status_code == 401

    assert context.academic.get("/api/teachers", headers=context.teacher_headers).status_code == 403
    for path in (
        "/api/periods",
        "/api/courses",
        "/api/students",
        f"/api/students/{context.student_id}",
        "/api/teachers",
        "/api/evaluations",
        "/api/enrollments",
        "/api/grades",
    ):
        assert context.academic.post(path, headers=context.student_headers, json={}).status_code == 403

    invalid = context.academic.get("/api/periods", headers={"Authorization": "Bearer invalid"})
    assert invalid.status_code == 401

    from conftest import JWT_SECRET
    import jwt

    from services.identity.app.settings import JWT_AUDIENCE, JWT_ISSUER

    altered_role_token = jwt.encode(
        {
            "sub": str(context.teacher_id),
            "role": "admin",
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    assert context.academic.get(
        "/api/periods",
        headers={"Authorization": f"Bearer {altered_role_token}"},
    ).status_code == 401
    expired_token = jwt.encode(
        {
            "sub": str(context.admin_id),
            "role": "admin",
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "iat": datetime.now(timezone.utc) - timedelta(minutes=31),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    assert context.academic.get(
        "/api/periods",
        headers={"Authorization": f"Bearer {expired_token}"},
    ).status_code == 401


def test_academic_period_course_crud_pagination_and_duplicate_conflicts(service_context) -> None:
    context = service_context
    payload = {
        "code": f"NEW-{uuid4().hex}",
        "name": "New test period",
        "start_date": "2027-01-01",
        "end_date": "2027-06-30",
    }
    created = context.academic.post("/api/periods", headers=context.admin_headers, json=payload)
    assert created.status_code == 201
    period_id = created.json()["id"]
    assert context.academic.post("/api/periods", headers=context.admin_headers, json=payload).status_code == 409
    assert context.academic.post(
        "/api/periods",
        headers=context.admin_headers,
        json={**payload, "code": f"BAD-{uuid4().hex}", "start_date": "2027-12-01", "end_date": "2027-01-01"},
    ).status_code == 422
    listing = context.academic.get("/api/periods?limit=1&offset=0", headers=context.admin_headers)
    assert listing.status_code == 200 and len(listing.json()["items"]) == 1
    assert listing.json()["total"] >= 3
    assert context.academic.get(
        "/api/periods?limit=0",
        headers=context.admin_headers,
    ).status_code == 422

    course_payload = {
        "code": f"NEWC-{uuid4().hex}",
        "name": "New test course",
        "period_id": period_id,
        "teacher_id": str(context.teacher_id),
    }
    course = context.academic.post("/api/courses", headers=context.admin_headers, json=course_payload)
    assert course.status_code == 201
    assert context.academic.get(
        f"/api/courses?period_id={period_id}",
        headers=context.teacher_headers,
    ).json()["items"][0]["id"] == course.json()["id"]
    assert context.academic.get(
        f"/api/courses?period_id={uuid4()}",
        headers=context.admin_headers,
    ).json()["items"] == []
    assert context.academic.post(
        "/api/courses",
        headers=context.admin_headers,
        json={**course_payload, "period_id": str(uuid4())},
    ).status_code == 422
    assert context.academic.post("/api/courses", headers=context.teacher_headers, json=course_payload).status_code == 403
    evaluation = context.academic.post(
        "/api/evaluations",
        headers=context.admin_headers,
        json={
            "course_id": course.json()["id"],
            "code": f"NEW-E-{uuid4().hex}",
            "name": "New course evaluation",
            "weight": 100,
        },
    )
    assert evaluation.status_code == 201
    enrollment = context.academic.post(
        "/api/enrollments",
        headers=context.admin_headers,
        json={"student_id": str(context.student_id), "course_id": course.json()["id"]},
    )
    assert enrollment.status_code == 201
    grade = context.academic.post(
        "/api/grades",
        headers=context.teacher_headers,
        json={
            "enrollment_id": enrollment.json()["id"],
            "evaluation_id": evaluation.json()["id"],
            "score": "18.25",
        },
    )
    assert grade.status_code == 201
    assert context.academic.get(
        f"/api/grades?course_id={course.json()['id']}",
        headers=context.teacher_headers,
    ).json()["items"][0]["score"] == "18.25"

    with Session(context.engine) as session:
        assert session.get(Period, period_id) is not None
        assert session.get(Course, course.json()["id"]) is not None
        persisted_grade = session.get(Grade, grade.json()["id"])
        assert persisted_grade is not None
        assert persisted_grade.created_by == context.teacher_id


def test_academic_students_teachers_and_not_found_responses(service_context) -> None:
    context = service_context
    with Session(context.engine) as session:
        student_user_id = session.scalar(select(Student.user_id).where(Student.id == context.student_id))
    students = context.academic.get("/api/students?limit=1", headers=context.admin_headers)
    assert students.status_code == 200 and len(students.json()["items"]) == 1
    student = context.academic.get(f"/api/students/{context.student_id}", headers=context.teacher_headers)
    assert student.status_code == 200
    assert "email" not in student.json()
    assert context.academic.get(f"/api/students/{uuid4()}", headers=context.admin_headers).status_code == 404
    assert context.academic.get("/api/teachers", headers=context.admin_headers).status_code == 200
    assert context.academic.post(
        "/api/students",
        headers=context.admin_headers,
        json={"user_id": str(student_user_id), "student_code": "DUPLICATE", "display_name": "Duplicate"},
    ).status_code == 409
    assert context.academic.post(
        "/api/teachers",
        headers=context.admin_headers,
        json={"user_id": str(context.teacher_id), "display_name": "Duplicate Teacher"},
    ).status_code == 409
    assert context.academic.post(
        "/api/teachers",
        headers=context.admin_headers,
        json={"user_id": str(uuid4()), "display_name": "Unknown Teacher"},
    ).status_code == 422


def test_academic_enrollments_evaluations_and_grade_persistence(service_context) -> None:
    context = service_context
    enrollment_payload = {"student_id": str(context.student_id), "course_id": str(context.course_id)}
    assert context.academic.post("/api/enrollments", headers=context.admin_headers, json=enrollment_payload).status_code == 409
    assert context.academic.get(
        f"/api/enrollments?student_id={context.student_id}",
        headers=context.student_headers,
    ).json()["total"] == 1
    assert context.academic.post(
        "/api/enrollments",
        headers=context.admin_headers,
        json={"student_id": str(uuid4()), "course_id": str(context.course_id)},
    ).status_code == 422

    eval_payload = {
        "course_id": str(context.course_id),
        "code": f"NEW-E-{uuid4().hex}",
        "name": "New evaluation",
        "weight": 100,
        "is_mandatory": True,
    }
    evaluation = context.academic.post("/api/evaluations", headers=context.admin_headers, json=eval_payload)
    assert evaluation.status_code == 409
    assert context.academic.get(
        f"/api/evaluations?course_id={context.course_id}",
        headers=context.teacher_headers,
    ).json()["total"] == 1
    assert context.academic.post(
        "/api/evaluations",
        headers=context.admin_headers,
        json={**eval_payload, "course_id": str(uuid4())},
    ).status_code == 422
    assert context.academic.post("/api/evaluations", headers=context.teacher_headers, json=eval_payload).status_code == 403

    duplicate = context.academic.post(
        "/api/grades",
        headers=context.admin_headers,
        json={"enrollment_id": str(context.enrollment_id), "evaluation_id": str(context.evaluation_id), "score": 17},
    )
    assert duplicate.status_code == 409
    invalid = context.academic.post(
        "/api/grades",
        headers=context.admin_headers,
        json={"enrollment_id": str(context.enrollment_id), "evaluation_id": str(context.evaluation_id), "score": 21},
    )
    assert invalid.status_code == 422
    assert context.academic.post(
        "/api/grades",
        headers=context.admin_headers,
        json={"enrollment_id": str(uuid4()), "evaluation_id": str(context.evaluation_id), "score": 14},
    ).status_code == 422

    own = context.academic.get(f"/api/grades?course_id={context.course_id}", headers=context.teacher_headers)
    assert own.status_code == 200 and own.json()["total"] == 1
    assert context.academic.get("/api/grades", headers=context.teacher_headers).json()["total"] == 1
    foreign = context.academic.get(f"/api/grades?course_id={context.other_course_id}", headers=context.teacher_headers)
    assert foreign.status_code == 403
    assert context.academic.get(
        f"/api/grades?course_id={context.other_course_id}",
        headers=context.student_headers,
    ).json()["total"] == 0
    assert context.academic.get(
        f"/api/grades?course_id={context.course_id}&limit=1&offset=0",
        headers=context.admin_headers,
    ).json()["total"] == 1
    assert context.academic.get(
        f"/api/grades?course_id=%27%20OR%201%3D1",
        headers=context.admin_headers,
    ).status_code == 422
    assert context.academic.get(
        f"/api/grades?course_id={uuid4()}",
        headers=context.admin_headers,
    ).status_code == 200

    with Session(context.engine) as session:
        persisted = session.scalar(select(Grade).where(Grade.id == context.grade_id))
        assert persisted is not None and str(persisted.score) == "15.00"
