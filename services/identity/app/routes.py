from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from database.models import Student, Teacher, User, UserRole
from .dependencies import (
    AuthenticatedUser,
    get_current_user,
    get_session,
    get_settings,
    require_roles,
)
from .schemas import (
    ActiveUpdate,
    IdentitySummary,
    LoginRequest,
    LoginResponse,
    UserCreate,
    UserListResponse,
    UserRead,
    UserUpdate,
)
from .security import (
    create_access_token,
    hash_password,
    identity_summary,
    password_hasher,
    verify_password,
)
from .settings import JWT_TTL_SECONDS, Settings


router = APIRouter(prefix="/api")


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail={"code": "invalid_credentials", "message": "Invalid email or password"},
        headers={"WWW-Authenticate": "Bearer"},
    )


def _to_user_read(user: User) -> UserRead:
    return UserRead(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        student_id=user.student.id if user.student is not None else None,
        teacher_id=user.teacher.id if user.teacher is not None else None,
    )


@router.post("/auth/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    email = str(payload.email).strip().lower()
    password = payload.password.get_secret_value()
    user = session.scalar(select(User).where(User.email == email))

    if user is None:
        password_hasher.hash(password)
        raise _invalid_credentials()
    password_valid = verify_password(user.password_hash, password)
    if not password_valid or not user.is_active:
        raise _invalid_credentials()

    return LoginResponse(
        access_token=create_access_token(user, settings),
        expires_in=JWT_TTL_SECONDS,
        user=identity_summary(user.id, user.email, user.display_name, user.role),
    )


@router.post("/auth/logout", status_code=204)
def logout(
    _current_user: AuthenticatedUser = Depends(get_current_user),
) -> Response:
    return Response(status_code=204)


@router.get("/auth/me", response_model=IdentitySummary)
def read_current_user(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> IdentitySummary:
    return identity_summary(
        current_user.id,
        current_user.email,
        current_user.display_name,
        current_user.role,
    )


@router.get("/users", response_model=UserListResponse)
def list_users(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    role: UserRole | None = None,
    _administrator: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    session: Session = Depends(get_session),
) -> UserListResponse:
    filters = () if role is None else (User.role == role,)
    total = session.scalar(select(func.count(User.id)).where(*filters)) or 0
    users = session.scalars(
        select(User)
        .options(selectinload(User.student), selectinload(User.teacher))
        .where(*filters)
        .order_by(User.created_at, User.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return UserListResponse(
        items=[_to_user_read(user) for user in users],
        limit=limit,
        offset=offset,
        total=total,
    )


@router.post("/users", response_model=UserRead, status_code=201)
def create_user(
    payload: UserCreate,
    _administrator: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    session: Session = Depends(get_session),
) -> UserRead:
    user = User(
        email=str(payload.email).strip().lower(),
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password.get_secret_value()),
        role=payload.role,
        is_active=True,
    )

    try:
        with session.begin_nested():
            session.add(user)
            session.flush()
            if payload.role == UserRole.STUDENT:
                if payload.student_code is None:
                    raise HTTPException(
                        status_code=422,
                        detail={
                            "code": "student_code_required",
                            "message": "student_code is required for student accounts",
                        },
                    )
                session.add(
                    Student(
                        id=payload.student_id or uuid4(),
                        user_id=user.id,
                        student_code=payload.student_code,
                        display_name=user.display_name,
                        email=user.email,
                        is_demo=False,
                        is_active=True,
                    )
                )
            elif payload.role == UserRole.TEACHER:
                session.add(
                    Teacher(
                        id=payload.teacher_id or uuid4(),
                        user_id=user.id,
                        display_name=user.display_name,
                        is_demo=False,
                        is_active=True,
                    )
                )
            session.flush()
            session.expire(user, ["student", "teacher"])
            result = _to_user_read(user)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail={"code": "identity_conflict", "message": "The account conflicts with existing data"},
        ) from None
    return result


@router.get("/users/{user_id}", response_model=UserRead)
def read_user(
    user_id: UUID,
    _administrator: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    session: Session = Depends(get_session),
) -> UserRead:
    user = session.scalar(
        select(User)
        .options(selectinload(User.student), selectinload(User.teacher))
        .where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "user_not_found", "message": "User not found"},
        )
    return _to_user_read(user)


@router.put("/users/{user_id}", response_model=UserRead)
def update_user(
    user_id: UUID,
    payload: UserUpdate,
    _administrator: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    session: Session = Depends(get_session),
) -> UserRead:
    try:
        with session.begin_nested():
            user = session.scalar(
                select(User)
                .options(selectinload(User.student), selectinload(User.teacher))
                .where(User.id == user_id)
                .with_for_update()
            )
            if user is None:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "user_not_found", "message": "User not found"},
                )

            old_role = user.role
            if old_role != payload.role:
                if user.student is not None:
                    session.delete(user.student)
                if user.teacher is not None:
                    session.delete(user.teacher)
                user.role = payload.role
                if payload.role == UserRole.STUDENT:
                    if not payload.student_code:
                        raise HTTPException(
                            status_code=422,
                            detail={
                                "code": "student_code_required",
                                "message": "student_code is required when changing to student",
                            },
                        )
                    session.add(
                        Student(
                            user_id=user.id,
                            student_code=payload.student_code.strip(),
                            display_name=payload.display_name.strip(),
                            email=str(payload.email).strip().lower(),
                            is_demo=False,
                            is_active=True,
                        )
                    )
                elif payload.role == UserRole.TEACHER:
                    session.add(
                        Teacher(
                            user_id=user.id,
                            display_name=payload.display_name.strip(),
                            is_demo=False,
                            is_active=True,
                        )
                    )
            elif payload.role == UserRole.STUDENT:
                if user.student is None:
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": "academic_profile_missing",
                            "message": "Student account has no academic profile",
                        },
                    )
                if payload.student_code is not None:
                    user.student.student_code = payload.student_code.strip()
                user.student.display_name = payload.display_name.strip()
                user.student.email = str(payload.email).strip().lower()
            elif payload.role == UserRole.TEACHER:
                if user.teacher is None:
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": "academic_profile_missing",
                            "message": "Teacher account has no academic profile",
                        },
                    )
                user.teacher.display_name = payload.display_name.strip()

            user.email = str(payload.email).strip().lower()
            user.display_name = payload.display_name.strip()
            session.flush()
            session.expire(user, ["student", "teacher"])
            result = _to_user_read(user)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "account_update_conflict",
                "message": "The account update conflicts with existing data or relationships",
            },
        ) from None
    return result


@router.patch("/users/{user_id}/active", status_code=204)
def update_user_active(
    user_id: UUID,
    payload: ActiveUpdate,
    _administrator: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    session: Session = Depends(get_session),
) -> Response:
    with session.begin_nested():
        user = session.scalar(
            select(User).where(User.id == user_id).with_for_update()
        )
        if user is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "user_not_found", "message": "User not found"},
            )
        user.is_active = payload.is_active
        session.flush()
    session.commit()
    return Response(status_code=204)
