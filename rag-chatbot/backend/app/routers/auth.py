"""Authentication and tenant public discovery endpoints."""

from __future__ import annotations

import ipaddress
import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_active_company_by_slug, get_current_user
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.db.models import Company, RefreshToken, User, UserRole
from app.db.session import get_db
from app.models.auth_schemas import (
    AdminLoginRequest,
    AuthMeResponse,
    CompanyPublicResponse,
    LogoutRequest,
    LogoutResponse,
    RefreshTokenRequest,
    TokenResponse,
    UserResponse,
    VisitorSessionRequest,
)

router = APIRouter(tags=["auth"])


def _extract_client_ip(request: Request) -> str | None:
    """Return a valid IPv4/IPv6 string for PostgreSQL INET storage, or None."""
    forwarded = request.headers.get("x-forwarded-for")
    candidate = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else None)
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def _company_public(company: Company | None) -> CompanyPublicResponse | None:
    if company is None:
        return None
    return CompanyPublicResponse(
        id=company.id,
        name=company.name,
        slug=company.slug,
        logo_url=company.logo_url,
        welcome_message=company.welcome_message,
        primary_color=company.primary_color,
        chat_url_path=f"/c/{company.slug}",
    )


def _issue_session_tokens(
    db: Session,
    *,
    user: User,
    company: Company | None,
    request: Request,
) -> TokenResponse:
    """Create a JWT access token + persistent hashed refresh token row."""
    now = datetime.now(timezone.utc)
    user.last_login_at = now

    access_token, expires_in = create_access_token(
        user_id=user.id,
        role=user.role,
        company_id=user.company_id,
    )
    raw_refresh, refresh_hash, refresh_expires_at = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_hash,
            expires_at=refresh_expires_at,
            user_agent=request.headers.get("user-agent"),
            ip_address=_extract_client_ip(request),
        )
    )
    db.commit()
    db.refresh(user)

    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
        company=_company_public(company),
    )


# ------------------------------------------------------------------ Public tenant metadata


@router.get(
    "/c/{slug}/public",
    response_model=CompanyPublicResponse,
    summary="Get public branding and metadata for a company's chat link",
)
def get_company_public_info(
    company: Company = Depends(get_active_company_by_slug),
) -> CompanyPublicResponse:
    return _company_public(company)  # type: ignore[return-value]


# ------------------------------------------------------------------ Anonymous Visitor Session (/c/{slug})


@router.post(
    "/c/{slug}/visitor",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a zero-login anonymous visitor session for a company chat link",
)
def create_visitor_session(
    request: Request,
    body: VisitorSessionRequest | None = Body(default=None),
    company: Company = Depends(get_active_company_by_slug),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Provision an anonymous customer identity automatically (no login form required)."""
    visitor_id = uuid.uuid4()
    short_tag = visitor_id.hex[:6].upper()
    display_name = (body.display_name if body and body.display_name else f"Visitor #{short_tag}")

    user = User(
        id=visitor_id,
        company_id=company.id,
        created_by=None,
        email=f"visitor-{visitor_id.hex}@guest.local",
        password_hash=hash_password(secrets.token_urlsafe(32)),
        full_name=display_name,
        role=UserRole.CUSTOMER,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return _issue_session_tokens(db, user=user, company=company, request=request)


# ------------------------------------------------------------------ Admin / Super Admin Auth


@router.post(
    "/auth/login",
    response_model=TokenResponse,
    summary="Authenticate a Super Admin or Company Admin account",
)
def login_admin(
    body: AdminLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    normalized_email = str(body.email).strip().lower()

    if body.company_slug:
        company = db.execute(
            select(Company).where(Company.slug == body.company_slug)
        ).scalar_one_or_none()
        if company is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        user = db.execute(
            select(User).where(
                User.company_id == company.id,
                User.role == UserRole.ADMIN,
                func.lower(User.email) == normalized_email,
            )
        ).scalar_one_or_none()
        candidates = [user] if user is not None else []
    else:
        candidates = list(
            db.execute(
                select(User).where(
                    User.role.in_([UserRole.SUPER_ADMIN, UserRole.ADMIN]),
                    func.lower(User.email) == normalized_email,
                )
            ).scalars()
        )

    matched = [u for u in candidates if verify_password(body.password, u.password_hash)]
    if not matched:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if len(matched) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Multiple company admin accounts match this email. Please provide company_slug.",
        )

    user = matched[0]
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated.",
        )

    company = db.get(Company, user.company_id) if user.company_id is not None else None
    if user.company_id is not None and (company is None or not company.is_active):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This company account is currently inactive.",
        )

    return _issue_session_tokens(db, user=user, company=company, request=request)


# ------------------------------------------------------------------ Token Refresh / Logout / Me


@router.post(
    "/auth/refresh",
    response_model=TokenResponse,
    summary="Rotate a refresh token and issue a fresh access/refresh token pair",
)
def refresh_session(
    body: RefreshTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    now = datetime.now(timezone.utc)
    token_hash = hash_refresh_token(body.refresh_token)
    stored = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).scalar_one_or_none()

    if stored is None or stored.revoked_at is not None or stored.expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        )

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        stored.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or no longer exists.",
        )

    company = db.get(Company, user.company_id) if user.company_id is not None else None
    if user.company_id is not None and (company is None or not company.is_active):
        stored.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This company account is currently inactive.",
        )

    # Rotate: revoke the used refresh token before issuing the replacement.
    stored.revoked_at = now
    db.flush()
    return _issue_session_tokens(db, user=user, company=company, request=request)


@router.post(
    "/auth/logout",
    response_model=LogoutResponse,
    summary="Revoke a refresh token to sign out",
)
def logout(
    body: LogoutRequest,
    db: Session = Depends(get_db),
) -> LogoutResponse:
    token_hash = hash_refresh_token(body.refresh_token)
    stored = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).scalar_one_or_none()
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return LogoutResponse(status="ok")


@router.get(
    "/auth/me",
    response_model=AuthMeResponse,
    summary="Return the authenticated user and company context",
)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    company = (
        db.get(Company, current_user.company_id)
        if current_user.company_id is not None
        else None
    )
    return AuthMeResponse(
        user=UserResponse.model_validate(current_user),
        company=_company_public(company),
    )
