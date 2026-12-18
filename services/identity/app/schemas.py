from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)

from database.models import UserRole


DisplayName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
StudentCode = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(RequestModel):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class IdentitySummary(BaseModel):
    id: UUID
    email: EmailStr
    display_name: str
    role: UserRole


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int
    user: IdentitySummary


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    display_name: str
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime
    student_id: UUID | None = None
    teacher_id: UUID | None = None


class UserListResponse(BaseModel):
    items: list[UserRead]
    limit: int
    offset: int
    total: int


class UserCreate(RequestModel):
    email: EmailStr
    display_name: DisplayName
    role: UserRole
    password: SecretStr = Field(min_length=12, max_length=128)
    student_id: UUID | None = None
    teacher_id: UUID | None = None
    student_code: StudentCode | None = None

    @model_validator(mode="after")
    def validate_academic_profile(self) -> Self:
        if self.role == UserRole.STUDENT:
            if not self.student_code or self.teacher_id is not None:
                raise ValueError("Student accounts require student_code and cannot set teacher_id")
        elif self.role == UserRole.TEACHER:
            if self.student_id is not None or self.student_code is not None:
                raise ValueError("Teacher accounts cannot set student profile fields")
        elif any(
            value is not None
            for value in (self.student_id, self.teacher_id, self.student_code)
        ):
            raise ValueError("Administrator accounts do not have an academic profile")
        return self


class UserUpdate(RequestModel):
    email: EmailStr
    display_name: DisplayName
    role: UserRole
    student_code: StudentCode | None = None

    @model_validator(mode="after")
    def validate_student_code(self) -> Self:
        if self.role != UserRole.STUDENT and self.student_code is not None:
            raise ValueError("student_code is only valid for student accounts")
        return self


class ActiveUpdate(RequestModel):
    is_active: bool


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
