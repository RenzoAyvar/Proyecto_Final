from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import UUID

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from database.models import Course, Enrollment, Grade, Period, Student, User, UserRole

JWT_ISSUER = "edutrack-identity"
JWT_AUDIENCE = "edutrack-services"
bearer = HTTPBearer(auto_error=False)


class AuthUser(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: UUID
    role: UserRole


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.environ.get("DATABASE_URL")
    jwt_secret = os.environ.get("JWT_SECRET")
    if not database_url or not jwt_secret:
        raise RuntimeError("DATABASE_URL and JWT_SECRET must be supplied")
    if database_url.startswith(("postgresql://", "postgres://")):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1).replace("postgres://", "postgresql+psycopg://", 1)
    app.state.engine = create_engine(database_url, pool_pre_ping=True)
    app.state.jwt_secret = jwt_secret
    try:
        yield
    finally:
        app.state.engine.dispose()


app = FastAPI(title="EduTrack Analytics", lifespan=lifespan)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def require(*roles: UserRole):
    def dependency(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
        request: Request = None,
        session: Session = Depends(get_session),
    ) -> AuthUser:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(401, detail={"code": "unauthorized", "message": "Valid authentication is required"})
        try:
            claims = jwt.decode(credentials.credentials, request.app.state.jwt_secret, algorithms=["HS256"], issuer=JWT_ISSUER, audience=JWT_AUDIENCE)
            user_id = UUID(claims["sub"])
            role = UserRole(claims["role"])
        except Exception:
            raise HTTPException(401, detail={"code": "unauthorized", "message": "Valid authentication is required"}) from None
        user = session.scalar(select(User).where(User.id == user_id))
        if user is None or not user.is_active or user.role != role:
            raise HTTPException(401, detail={"code": "unauthorized", "message": "Valid authentication is required"})
        if role not in roles:
            raise HTTPException(403, detail={"code": "forbidden", "message": "Insufficient permissions"})
        return AuthUser(id=user.id, role=user.role)
    return dependency


def average(session: Session, filters=()):
    value = session.scalar(select(func.avg(Grade.score)).where(*filters))
    return None if value is None else float(Decimal(str(value)).quantize(Decimal("0.01")))


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "analytics"}


@app.get("/api/analytics/summary")
def summary(period_id: UUID | None = None, course_id: UUID | None = None, _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    filters = []
    if course_id:
        filters.append(Grade.course_id == course_id)
    if period_id:
        filters.append(Course.period_id == period_id)
    general = session.scalar(select(func.avg(Grade.score)).join(Course, Course.id == Grade.course_id).where(*filters))
    passing = session.scalar(select(func.count()).select_from(Grade).join(Course, Course.id == Grade.course_id).where(*filters, Grade.score >= 11))
    total = session.scalar(select(func.count()).select_from(Grade).join(Course, Course.id == Grade.course_id).where(*filters)) or 0
    enrollment_filters = [Enrollment.is_active.is_(True), Course.is_active.is_(True)]
    if course_id:
        enrollment_filters.append(Enrollment.course_id == course_id)
    if period_id:
        enrollment_filters.append(Course.period_id == period_id)
    enrolled = session.scalar(
        select(func.count(func.distinct(Enrollment.student_id)))
        .select_from(Enrollment)
        .join(Course, Course.id == Enrollment.course_id)
        .where(*enrollment_filters)
    ) or 0
    return {"average": None if general is None else round(float(general), 2), "approval_rate": round((passing or 0) * 100 / total, 2) if total else 0.0, "disapproval_rate": round(((total - (passing or 0)) * 100 / total), 2) if total else 0.0, "students_enrolled": enrolled, "grades_count": total}


@app.get("/api/analytics/distribution")
def distribution(period_id: UUID | None = None, course_id: UUID | None = None, _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    filters = []
    if period_id is not None:
        filters.append(Course.period_id == period_id)
    if course_id is not None:
        filters.append(Grade.course_id == course_id)
    buckets = [
        ("0-10", Grade.score < 11),
        ("11-15", Grade.score >= 11, Grade.score <= 15),
        ("16-20", Grade.score > 15),
    ]
    result = {}
    for bucket in buckets:
        result[bucket[0]] = session.scalar(
            select(func.count())
            .select_from(Grade)
            .join(Course, Course.id == Grade.course_id)
            .where(*filters, *bucket[1:])
        ) or 0
    return {"distribution": result}


@app.get("/api/analytics/by-course")
def by_course(period_id: UUID | None = None, course_id: UUID | None = None, _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    filters = []
    if period_id is not None:
        filters.append(Course.period_id == period_id)
    if course_id is not None:
        filters.append(Course.id == course_id)
    rows = session.execute(
        select(Course.id, Course.code, Course.name, func.avg(Grade.score), func.count(Grade.id))
        .join(Grade, Grade.course_id == Course.id)
        .where(*filters)
        .group_by(Course.id, Course.code, Course.name)
        .order_by(Course.code)
    ).all()
    return {"items": [{"course_id": row.id, "code": row.code, "name": row.name, "average": None if row[3] is None else round(float(row[3]), 2), "grades_count": row[4]} for row in rows]}


@app.get("/api/analytics/by-period")
def by_period(period_id: UUID | None = None, course_id: UUID | None = None, _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    filters = []
    if period_id is not None:
        filters.append(Period.id == period_id)
    if course_id is not None:
        filters.append(Course.id == course_id)
    rows = session.execute(
        select(Period.id, Period.code, Period.name, func.avg(Grade.score), func.count(Grade.id))
        .join(Course, Course.period_id == Period.id)
        .join(Grade, Grade.course_id == Course.id)
        .where(*filters)
        .group_by(Period.id, Period.code, Period.name)
        .order_by(Period.start_date)
    ).all()
    return {"items": [{"period_id": row.id, "code": row.code, "name": row.name, "average": None if row[3] is None else round(float(row[3]), 2), "grades_count": row[4]} for row in rows]}


@app.get("/api/analytics/evolution")
def evolution(course_id: UUID | None = None, _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    filters = () if course_id is None else (Course.id == course_id,)
    rows = session.execute(
        select(Period.id, Period.code, Period.name, Period.start_date, func.avg(Grade.score), func.count(Grade.id))
        .join(Course, Course.period_id == Period.id)
        .join(Grade, Grade.course_id == Course.id)
        .where(*filters)
        .group_by(Period.id, Period.code, Period.name, Period.start_date)
        .order_by(Period.start_date)
    ).all()
    return {"items": [{"period_id": row.id, "code": row.code, "name": row.name, "average": round(float(row[4]), 2), "grades_count": row[5]} for row in rows]}
