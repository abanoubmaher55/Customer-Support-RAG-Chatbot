"""Pydantic schemas for authentication, tenant discovery, and Super Admin provisioning."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# Company chats are served at the site root (/{slug}), so these paths can't be slugs.
# Keep in sync with RESERVED_SLUGS in frontend/lib/slug.ts.
RESERVED_SLUGS = frozenset({"admin", "super-admin", "c", "api", "404", "500"})
HEX_COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+$")


def _validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or len(cleaned) > 255 or not EMAIL_PATTERN.match(cleaned):
        raise ValueError("Please provide a valid email address.")
    return cleaned


NormalizedEmail = Annotated[str, AfterValidator(_validate_email)]


def _clean_slug(value: str) -> str:
    cleaned = value.strip().lower()
    if not SLUG_PATTERN.match(cleaned):
        raise ValueError(
            "Slug must be lowercase alphanumeric words separated by single hyphens (e.g. 'acme-corp')."
        )
    if cleaned in RESERVED_SLUGS:
        raise ValueError(f"'{cleaned}' is reserved by the site and can't be used as a company slug.")
    return cleaned


def _clean_hex_color(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not HEX_COLOR_PATTERN.match(cleaned):
        raise ValueError("primary_color must be a 6-digit hex color like '#2563EB'.")
    return cleaned


def _clean_non_empty(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    return cleaned


# ------------------------------------------------------------------ Shared / Public


class CompanyPublicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    logo_url: str | None = None
    welcome_message: str | None = None
    primary_color: str | None = None
    chat_url_path: str = Field(..., description="Customer chat URL path, e.g. '/c/acme'.")


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    role: str
    company_id: UUID | None = None
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class AuthMeResponse(BaseModel):
    user: UserResponse
    company: CompanyPublicResponse | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Access token lifetime in seconds.")
    user: UserResponse
    company: CompanyPublicResponse | None = None


class LogoutResponse(BaseModel):
    status: str = "ok"


# ------------------------------------------------------------------ Auth Requests


class AdminLoginRequest(BaseModel):
    email: NormalizedEmail
    password: str = Field(..., min_length=1, max_length=256)
    company_slug: str | None = Field(
        default=None,
        max_length=80,
        description="Optional company slug to disambiguate if the same email is admin in multiple companies.",
    )

    @field_validator("company_slug")
    @classmethod
    def validate_company_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned or None


class VisitorSessionRequest(BaseModel):
    display_name: str | None = Field(
        default=None,
        max_length=120,
        description="Optional visitor label; defaults to an auto-generated guest label.",
    )

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, max_length=512)


# ------------------------------------------------------------------ Super Admin Schemas


class CompanyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    slug: str = Field(..., min_length=2, max_length=80)
    logo_url: str | None = Field(default=None, max_length=2048)
    welcome_message: str | None = Field(default=None, max_length=1000)
    primary_color: str | None = Field(default=None, max_length=7)
    settings: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _clean_non_empty(value, "name")

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        return _clean_slug(value)

    @field_validator("primary_color")
    @classmethod
    def validate_color(cls, value: str | None) -> str | None:
        return _clean_hex_color(value)


class CompanyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    logo_url: str | None = Field(default=None, max_length=2048)
    welcome_message: str | None = Field(default=None, max_length=1000)
    primary_color: str | None = Field(default=None, max_length=7)
    settings: dict[str, Any] | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_non_empty(value, "name")

    @field_validator("primary_color")
    @classmethod
    def validate_color(cls, value: str | None) -> str | None:
        return _clean_hex_color(value)


class CompanyDetailResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    chat_url_path: str
    created_by: UUID | None = None
    logo_url: str | None = None
    welcome_message: str | None = None
    primary_color: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    is_active: bool
    admin_count: int = 0
    customer_count: int = 0
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class CompanyListResponse(BaseModel):
    companies: list[CompanyDetailResponse]


class CompanyAdminCreateRequest(BaseModel):
    email: NormalizedEmail
    password: str = Field(..., min_length=8, max_length=256)
    full_name: str = Field(..., min_length=1, max_length=120)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        return _clean_non_empty(value, "full_name")


class CompanyAdminUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=256)
    is_active: bool | None = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_non_empty(value, "full_name")


class CompanyAdminListResponse(BaseModel):
    company_id: UUID
    admins: list[UserResponse]
