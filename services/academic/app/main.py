from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from uuid import UUID

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine, func, select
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


app = FastAPI(title="EduTrack Academic", lifespan=lifespan)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    request: Request = None,
    session: Session = Depends(get_session),
) -> AuthUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Valid authentication is required"})
    try:
        claims = jwt.decode(
            credentials.credentials,
            request.app.state.jwt_secret,
            algorithms=["HS256"],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={"require": ["sub", "role", "iat", "exp", "iss", "aud"]},
        )
        user_id = UUID(claims["sub"])
        role = UserRole(claims["role"])
    except Exception:
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Valid authentication is required"}) from None
    user = session.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active or user.role != role:
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Valid authentication is required"})
    return AuthUser(id=user.id, role=user.role)


def require(*roles: UserRole):
    def dependency(user: AuthUser = Depends(current_user)) -> AuthUser:
        if user.role not in roles:
            raise HTTPException(403, detail={"code": "forbidden", "message": "Insufficient permissions"})
        return user
    return dependency


def page(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    return limit, offset


def conflict(error: Exception) -> HTTPException:
    return HTTPException(409, detail={"code": "academic_conflict", "message": "The operation conflicts with existing academic data"})


class PeriodCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    start_date: date
    end_date: date


class CourseCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    period_id: UUID
    teacher_id: UUID


class EnrollmentCreate(BaseModel):
    student_id: UUID
    course_id: UUID


class EvaluationCreate(BaseModel):
    course_id: UUID
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    weight: Decimal = Field(ge=0, le=100)
    is_mandatory: bool = True


class GradeCreate(BaseModel):
    enrollment_id: UUID
    evaluation_id: UUID
    score: Decimal = Field(ge=0, le=20)


def paginated(items, total, limit, offset):
    return {"items": items, "limit": limit, "offset": offset, "total": total}


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "academic"}


@app.get("/api/periods")
def list_periods(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER, UserRole.STUDENT)), session: Session = Depends(get_session)):
    total = session.scalar(select(func.count()).select_from(Period)) or 0
    items = session.scalars(select(Period).order_by(Period.start_date, Period.id).limit(limit).offset(offset)).all()
    return paginated([{"id": x.id, "code": x.code, "name": x.name, "start_date": x.start_date, "end_date": x.end_date} for x in items], total, limit, offset)


@app.post("/api/periods", status_code=201)
def create_period(payload: PeriodCreate, _u=Depends(require(UserRole.ADMIN)), session: Session = Depends(get_session)):
    if payload.end_date < payload.start_date:
        raise HTTPException(422, detail={"code": "invalid_period_dates", "message": "end_date must be on or after start_date"})
    item = Period(code=payload.code.strip(), name=payload.name.strip(), start_date=payload.start_date, end_date=payload.end_date)
    try:
        session.add(item)
        session.commit()
        session.refresh(item)
    except IntegrityError:
        session.rollback()
        raise conflict(Exception()) from None
    return {"id": item.id, "code": item.code, "name": item.name, "start_date": item.start_date, "end_date": item.end_date}


@app.get("/api/courses")
def list_courses(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), period_id: UUID | None = None, _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER, UserRole.STUDENT)), session: Session = Depends(get_session)):
    filters = () if period_id is None else (Course.period_id == period_id,)
    total = session.scalar(select(func.count()).select_from(Course).where(*filters)) or 0
    items = session.scalars(select(Course).where(*filters).order_by(Course.code).limit(limit).offset(offset)).all()
    return paginated([{"id": x.id, "code": x.code, "name": x.name, "period_id": x.period_id, "teacher_id": x.teacher_id, "is_active": x.is_active} for x in items], total, limit, offset)


@app.post("/api/courses", status_code=201)
def create_course(payload: CourseCreate, _u=Depends(require(UserRole.ADMIN)), session: Session = Depends(get_session)):
    if session.get(Period, payload.period_id) is None or session.get(Teacher, payload.teacher_id) is None:
        raise HTTPException(422, detail={"code": "invalid_course_reference", "message": "period_id or teacher_id does not exist"})
    item = Course(code=payload.code.strip(), name=payload.name.strip(), period_id=payload.period_id, teacher_id=payload.teacher_id)
    try:
        session.add(item)
        session.commit()
        session.refresh(item)
    except IntegrityError:
        session.rollback()
        raise conflict(Exception()) from None
    return {"id": item.id, "code": item.code, "name": item.name, "period_id": item.period_id, "teacher_id": item.teacher_id, "is_active": item.is_active}


@app.get("/api/students")
def list_students(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    total = session.scalar(select(func.count()).select_from(Student)) or 0
    items = session.scalars(select(Student).order_by(Student.student_code).limit(limit).offset(offset)).all()
    return paginated([{"id": x.id, "user_id": x.user_id, "student_code": x.student_code, "display_name": x.display_name, "is_active": x.is_active} for x in items], total, limit, offset)


@app.get("/api/students/{student_id}")
def read_student(student_id: UUID, _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    item = session.get(Student, student_id)
    if item is None:
        raise HTTPException(404, detail={"code": "student_not_found", "message": "Student not found"})
    return {"id": item.id, "user_id": item.user_id, "student_code": item.student_code, "display_name": item.display_name, "is_active": item.is_active}


class StudentCreate(BaseModel):
    user_id: UUID
    student_code: str = Field(min_length=1, max_length=50)
    display_name: str = Field(min_length=1, max_length=150)


class TeacherCreate(BaseModel):
    user_id: UUID
    display_name: str = Field(min_length=1, max_length=150)


@app.post("/api/students", status_code=201)
def create_student(payload: StudentCreate, _u=Depends(require(UserRole.ADMIN)), session: Session = Depends(get_session)):
    user = session.get(User, payload.user_id)
    if user is None or user.role != UserRole.STUDENT:
        raise HTTPException(422, detail={"code": "invalid_student_user", "message": "user_id must belong to an active student account"})
    item = Student(user_id=user.id, student_code=payload.student_code.strip(), display_name=payload.display_name.strip(), email=user.email)
    try:
        session.add(item)
        session.commit()
        session.refresh(item)
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, detail={"code": "student_conflict", "message": "Student data conflicts with existing records"}) from None
    return {"id": item.id, "user_id": item.user_id, "student_code": item.student_code, "display_name": item.display_name, "is_active": item.is_active}


@app.get("/api/teachers")
def list_teachers(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), _u=Depends(require(UserRole.ADMIN)), session: Session = Depends(get_session)):
    total = session.scalar(select(func.count()).select_from(Teacher)) or 0
    items = session.scalars(select(Teacher).order_by(Teacher.display_name).limit(limit).offset(offset)).all()
    return paginated([{"id": x.id, "user_id": x.user_id, "display_name": x.display_name, "is_active": x.is_active} for x in items], total, limit, offset)


@app.post("/api/teachers", status_code=201)
def create_teacher(payload: TeacherCreate, _u=Depends(require(UserRole.ADMIN)), session: Session = Depends(get_session)):
    user = session.get(User, payload.user_id)
    if user is None or user.role != UserRole.TEACHER:
        raise HTTPException(422, detail={"code": "invalid_teacher_user", "message": "user_id must belong to a teacher account"})
    item = Teacher(user_id=user.id, display_name=payload.display_name.strip())
    try:
        session.add(item)
        session.commit()
        session.refresh(item)
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, detail={"code": "teacher_conflict", "message": "Teacher data conflicts with existing records"}) from None
    return {"id": item.id, "user_id": item.user_id, "display_name": item.display_name, "is_active": item.is_active}


@app.get("/api/enrollments")
def list_enrollments(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), course_id: UUID | None = None, student_id: UUID | None = None, user=Depends(require(UserRole.ADMIN, UserRole.TEACHER, UserRole.STUDENT)), session: Session = Depends(get_session)):
    filters = []
    if course_id:
        filters.append(Enrollment.course_id == course_id)
    if student_id:
        filters.append(Enrollment.student_id == student_id)
    if user.role == UserRole.STUDENT:
        student = session.scalar(select(Student).where(Student.user_id == user.id))
        if student is None:
            raise HTTPException(403, detail={"code": "forbidden", "message": "Student academic profile is missing"})
        filters.append(Enrollment.student_id == student.id)
    total = session.scalar(select(func.count()).select_from(Enrollment).where(*filters)) or 0
    items = session.scalars(select(Enrollment).where(*filters).order_by(Enrollment.created_at, Enrollment.id).limit(limit).offset(offset)).all()
    return paginated([{"id": x.id, "student_id": x.student_id, "course_id": x.course_id, "is_active": x.is_active} for x in items], total, limit, offset)


@app.post("/api/enrollments", status_code=201)
def create_enrollment(payload: EnrollmentCreate, _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    if session.get(Student, payload.student_id) is None or session.get(Course, payload.course_id) is None:
        raise HTTPException(422, detail={"code": "invalid_enrollment_reference", "message": "student_id or course_id does not exist"})
    item = Enrollment(student_id=payload.student_id, course_id=payload.course_id)
    try:
        session.add(item)
        session.commit()
        session.refresh(item)
    except IntegrityError:
        session.rollback()
        raise conflict(Exception()) from None
    return {"id": item.id, "student_id": item.student_id, "course_id": item.course_id, "is_active": item.is_active}


@app.get("/api/evaluations")
def list_evaluations(course_id: UUID | None = None, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), _u=Depends(require(UserRole.ADMIN, UserRole.TEACHER, UserRole.STUDENT)), session: Session = Depends(get_session)):
    filters = () if course_id is None else (Evaluation.course_id == course_id,)
    total = session.scalar(select(func.count()).select_from(Evaluation).where(*filters)) or 0
    items = session.scalars(select(Evaluation).where(*filters).order_by(Evaluation.code).limit(limit).offset(offset)).all()
    return paginated([{"id": x.id, "course_id": x.course_id, "period_id": x.period_id, "code": x.code, "name": x.name, "weight": str(x.weight), "is_mandatory": x.is_mandatory, "is_active": x.is_active} for x in items], total, limit, offset)


@app.post("/api/evaluations", status_code=201)
def create_evaluation(payload: EvaluationCreate, _u=Depends(require(UserRole.ADMIN)), session: Session = Depends(get_session)):
    course = session.get(Course, payload.course_id)
    if course is None:
        raise HTTPException(422, detail={"code": "invalid_evaluation_reference", "message": "course_id does not exist"})
    item = Evaluation(course_id=course.id, period_id=course.period_id, code=payload.code.strip(), name=payload.name.strip(), weight=payload.weight, is_mandatory=payload.is_mandatory)
    try:
        session.add(item)
        session.commit()
        session.refresh(item)
    except IntegrityError:
        session.rollback()
        raise conflict(Exception()) from None
    return {"id": item.id, "course_id": item.course_id, "period_id": item.period_id, "code": item.code, "name": item.name, "weight": str(item.weight), "is_mandatory": item.is_mandatory, "is_active": item.is_active}


@app.get("/api/grades")
def list_grades(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), course_id: UUID | None = None, user=Depends(require(UserRole.ADMIN, UserRole.TEACHER, UserRole.STUDENT)), session: Session = Depends(get_session)):
    filters = []
    if course_id:
        filters.append(Grade.course_id == course_id)
    if user.role == UserRole.TEACHER:
        teacher = session.scalar(select(Teacher).where(Teacher.user_id == user.id))
        if teacher is None:
            raise HTTPException(403, detail={"code": "forbidden", "message": "Teacher academic profile is missing"})
        if course_id is not None:
            course = session.get(Course, course_id)
            if course is None:
                raise HTTPException(404, detail={"code": "course_not_found", "message": "Course not found"})
            if course.teacher_id != teacher.id:
                raise HTTPException(403, detail={"code": "forbidden", "message": "The teacher does not own this course"})
        filters.append(Grade.course_id.in_(select(Course.id).where(Course.teacher_id == teacher.id)))
    if user.role == UserRole.STUDENT:
        student = session.scalar(select(Student).where(Student.user_id == user.id))
        if student is None:
            raise HTTPException(403, detail={"code": "forbidden", "message": "Student academic profile is missing"})
        enrollment_ids = session.scalars(select(Enrollment.id).where(Enrollment.student_id == student.id)).all()
        filters.append(Grade.enrollment_id.in_(enrollment_ids))
    total = session.scalar(select(func.count()).select_from(Grade).where(*filters)) or 0
    items = session.scalars(select(Grade).where(*filters).order_by(Grade.updated_at, Grade.id).limit(limit).offset(offset)).all()
    return paginated([{"id": x.id, "enrollment_id": x.enrollment_id, "course_id": x.course_id, "evaluation_id": x.evaluation_id, "score": str(x.score)} for x in items], total, limit, offset)


@app.post("/api/grades", status_code=201)
def create_grade(payload: GradeCreate, user=Depends(require(UserRole.ADMIN, UserRole.TEACHER)), session: Session = Depends(get_session)):
    enrollment = session.get(Enrollment, payload.enrollment_id)
    evaluation = session.get(Evaluation, payload.evaluation_id)
    if enrollment is None or evaluation is None or enrollment.course_id != evaluation.course_id:
        raise HTTPException(422, detail={"code": "invalid_grade_reference", "message": "Enrollment and evaluation must belong to the same course"})
    if user.role == UserRole.TEACHER:
        teacher = session.scalar(select(Teacher).where(Teacher.user_id == user.id))
        course = session.get(Course, enrollment.course_id)
        if teacher is None or course is None or course.teacher_id != teacher.id:
            raise HTTPException(403, detail={"code": "forbidden", "message": "The teacher does not own this course"})
    item = Grade(enrollment_id=payload.enrollment_id, course_id=enrollment.course_id, evaluation_id=payload.evaluation_id, score=payload.score, created_by=user.id, updated_by=user.id)
    try:
        session.add(item)
        session.commit()
        session.refresh(item)
    except IntegrityError:
        session.rollback()
        raise conflict(Exception()) from None
    return {"id": item.id, "enrollment_id": item.enrollment_id, "course_id": item.course_id, "evaluation_id": item.evaluation_id, "score": str(item.score)}
