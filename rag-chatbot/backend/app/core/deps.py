"""FastAPI authentication, RBAC, and tenant/RLS context dependencies."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import TokenValidationError, decode_access_token
from app.db.models import Company, User, UserRole
from app.db.session import get_db, set_rls_context

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class TenantAuthContext:
    """Verified user + company pair bound to an RLS-enforced SQLAlchemy session."""

    user: User
    company: Company


def get_active_company_by_slug(
    slug: str = Path(..., min_length=1, max_length=80, description="Company URL slug."),
    db: Session = Depends(get_db),
) -> Company:
    """Resolve an active tenant by its public URL slug or raise 404."""
    normalized = slug.strip().lower()
    company = db.execute(
        select(Company).where(Company.slug == normalized, Company.is_active.is_(True))
    ).scalar_one_or_none()
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company '{slug}' was not found.",
        )
    return company


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Decode Bearer JWT and return the active User row (verifying active tenant too)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except TokenValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.get(User, payload.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.role != payload.role or user.company_id != payload.company_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token claims no longer match account state. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.company_id is not None:
        company = db.get(Company, user.company_id)
        if company is None or not company.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This company account is currently inactive.",
            )

    return user


def require_super_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Allow only platform super_admin users (company & admin provisioning)."""
    if current_user.role != UserRole.SUPER_ADMIN or current_user.company_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin privileges are required.",
        )
    return current_user


def require_company_admin(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantAuthContext:
    """Allow only company admins and activate transaction-local PostgreSQL RLS.

    Blocks both customers and super_admin from company KB, analytics, and chat logs.
    """
    if current_user.role != UserRole.ADMIN or current_user.company_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Company Admin privileges are required.",
        )

    company = db.get(Company, current_user.company_id)
    if company is None or not company.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This company account is currently inactive.",
        )

    set_rls_context(
        db,
        role=UserRole.ADMIN,
        company_id=company.id,
        user_id=current_user.id,
    )
    return TenantAuthContext(user=current_user, company=company)


def require_company_customer(
    company: Company = Depends(get_active_company_by_slug),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantAuthContext:
    """Allow only an authenticated customer belonging to the company in `/c/{slug}`."""
    if current_user.role != UserRole.CUSTOMER or current_user.company_id != company.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have customer access to this company.",
        )

    set_rls_context(
        db,
        role=UserRole.CUSTOMER,
        company_id=company.id,
        user_id=current_user.id,
    )
    return TenantAuthContext(user=current_user, company=company)
