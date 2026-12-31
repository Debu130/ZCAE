"""Authentication DTO schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class UserPublic(BaseModel):
    id: str
    username: str
    email: str | None = None
    role: str = "user"
    preferred_ai_provider: str | None = None


class AuthStatusResponse(BaseModel):
    auth_enabled: bool
    authenticated: bool
    expose_warning: bool
    allow_registration: bool = True
    user: UserPublic | None = None


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    email: str | None = Field(default=None, max_length=254)
    password: str = Field(min_length=8, max_length=256)


class LoginRequest(BaseModel):
    username: str | None = Field(default=None, max_length=254)
    email: str | None = Field(default=None, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    authenticated: bool
    access_token: str
    expires_at: int
    user: UserPublic | None = None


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
