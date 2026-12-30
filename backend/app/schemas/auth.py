"""Authentication DTO schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AuthStatusResponse(BaseModel):
    auth_enabled: bool
    authenticated: bool
    expose_warning: bool


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    authenticated: bool
    access_token: str
    expires_at: int


class LogoutResponse(BaseModel):
    authenticated: bool = False
    ok: bool = True


class PasswordUpdateRequest(BaseModel):
    current_password: str | None = Field(default=None, max_length=256)
    new_password: str | None = Field(default=None, max_length=256)
    disable: bool = False


class PasswordUpdateResponse(BaseModel):
    auth_enabled: bool
    message: str
