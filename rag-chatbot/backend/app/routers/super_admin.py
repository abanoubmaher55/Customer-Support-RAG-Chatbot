"""Super Admin endpoints for provisioning companies and company admins only."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import require_super_admin
from app.core.security import hash_password
from app.db.models import Company, DocumentRecord, RefreshToken, User, UserRole
from app.db.session import get_db
from app.models.auth_schemas import (
    CompanyAdminCreateRequest,
    CompanyAdminListResponse,
    CompanyAdminUpdateRequest,
    CompanyCreateRequest,
    CompanyDetailResponse,
    CompanyListResponse,
    CompanyUpdateRequest,
    UserResponse,
)

router = APIRouter(
    prefix="/super-admin",
    tags=["super-admin"],
    dependencies=[Depends(require_super_admin)],
)


def _company_detail(
    company: Company,
    *,
    admin_count: int = 0,
    customer_count: int = 0,
    document_count: int = 0,
) -> CompanyDetailResponse:
    return CompanyDetailResponse(
        id=company.id,
        name=company.name,
        slug=company.slug,
        chat_url_path=f"/c/{company.slug}",
        created_by=company.created_by,
        logo_url=company.logo_url,
        welcome_message=company.welcome_message,
        primary_color=company.primary_color,
        settings=company.settings or {},
        is_active=company.is_active,
        admin_count=admin_count,
        customer_count=customer_count,
        document_count=document_count,
        created_at=company.created_at,
        updated_at=company.updated_at,
    )


def _load_company_counts(
    db: Session,
    company_ids: list[UUID],
) -> tuple[dict[UUID, int], dict[UUID, int], dict[UUID, int]]:
    if not company_ids:
        return {}, {}, {}

    user_rows = db.execute(
        select(User.company_id, User.role, func.count(User.id))
        .where(User.company_id.in_(company_ids))
        .group_by(User.company_id, User.role)
    ).all()
    admin_counts: dict[UUID, int] = {}
    customer_counts: dict[UUID, int] = {}
    for comp_id, role, count in user_rows:
        if role == UserRole.ADMIN:
            admin_counts[comp_id] = int(count)
        elif role == UserRole.CUSTOMER:
            customer_counts[comp_id] = int(count)

    doc_rows = db.execute(
        select(DocumentRecord.company_id, func.count(DocumentRecord.id))
        .where(DocumentRecord.company_id.in_(company_ids))
        .group_by(DocumentRecord.company_id)
    ).all()
    doc_counts = {comp_id: int(count) for comp_id, count in doc_rows}
    return admin_counts, customer_counts, doc_counts


# ------------------------------------------------------------------ Companies


@router.post(
    "/companies",
    response_model=CompanyDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new company tenant with its unique /c/{slug} link",
)
def create_company(
    body: CompanyCreateRequest,
    super_admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> CompanyDetailResponse:
    existing = db.execute(
        select(Company).where(Company.slug == body.slug)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Company slug '{body.slug}' is already in use.",
        )

    company = Company(
        name=body.name,
        slug=body.slug,
        created_by=super_admin.id,
        logo_url=body.logo_url,
        welcome_message=body.welcome_message,
        primary_color=body.primary_color,
        settings=body.settings,
        is_active=True,
    )
    db.add(company)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Company slug '{body.slug}' is already in use.",
        ) from exc

    db.refresh(company)
    return _company_detail(company)


@router.get(
    "/companies",
    response_model=CompanyListResponse,
    summary="List all provisioned companies with admin/customer/document counts",
)
def list_companies(
    db: Session = Depends(get_db),
) -> CompanyListResponse:
    companies = list(
        db.execute(select(Company).order_by(Company.created_at.desc())).scalars()
    )
    admin_counts, customer_counts, doc_counts = _load_company_counts(
        db, [c.id for c in companies]
    )
    return CompanyListResponse(
        companies=[
            _company_detail(
                c,
                admin_count=admin_counts.get(c.id, 0),
                customer_count=customer_counts.get(c.id, 0),
                document_count=doc_counts.get(c.id, 0),
            )
            for c in companies
        ]
    )


@router.get(
    "/companies/{company_id}",
    response_model=CompanyDetailResponse,
    summary="Get details for one company",
)
def get_company(
    company_id: UUID,
    db: Session = Depends(get_db),
) -> CompanyDetailResponse:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )
    admin_counts, customer_counts, doc_counts = _load_company_counts(db, [company.id])
    return _company_detail(
        company,
        admin_count=admin_counts.get(company.id, 0),
        customer_count=customer_counts.get(company.id, 0),
        document_count=doc_counts.get(company.id, 0),
    )


@router.patch(
    "/companies/{company_id}",
    response_model=CompanyDetailResponse,
    summary="Update company profile, settings, or active status",
)
def update_company(
    company_id: UUID,
    body: CompanyUpdateRequest,
    db: Session = Depends(get_db),
) -> CompanyDetailResponse:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )

    updates = body.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        setattr(company, field_name, value)

    db.commit()
    db.refresh(company)
    admin_counts, customer_counts, doc_counts = _load_company_counts(db, [company.id])
    return _company_detail(
        company,
        admin_count=admin_counts.get(company.id, 0),
        customer_count=customer_counts.get(company.id, 0),
        document_count=doc_counts.get(company.id, 0),
    )


# ------------------------------------------------------------------ Company Admins (1:N)


@router.post(
    "/companies/{company_id}/admins",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a company admin account (multiple admins per company supported)",
)
def create_company_admin(
    company_id: UUID,
    body: CompanyAdminCreateRequest,
    super_admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )

    normalized_email = str(body.email).strip().lower()
    existing = db.execute(
        select(User).where(
            User.company_id == company.id,
            func.lower(User.email) == normalized_email,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists in this company.",
        )

    admin_user = User(
        company_id=company.id,
        created_by=super_admin.id,
        email=normalized_email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add(admin_user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists in this company.",
        ) from exc

    db.refresh(admin_user)
    return UserResponse.model_validate(admin_user)


@router.get(
    "/companies/{company_id}/admins",
    response_model=CompanyAdminListResponse,
    summary="List all admin accounts belonging to a company",
)
def list_company_admins(
    company_id: UUID,
    db: Session = Depends(get_db),
) -> CompanyAdminListResponse:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )

    admins = list(
        db.execute(
            select(User)
            .where(User.company_id == company.id, User.role == UserRole.ADMIN)
            .order_by(User.created_at.asc())
        ).scalars()
    )
    return CompanyAdminListResponse(
        company_id=company.id,
        admins=[UserResponse.model_validate(a) for a in admins],
    )


@router.patch(
    "/admins/{user_id}",
    response_model=UserResponse,
    summary="Update a company admin's profile, password, or active status",
)
def update_company_admin(
    user_id: UUID,
    body: CompanyAdminUpdateRequest,
    db: Session = Depends(get_db),
) -> UserResponse:
    admin_user = db.execute(
        select(User).where(User.id == user_id, User.role == UserRole.ADMIN)
    ).scalar_one_or_none()
    if admin_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company admin not found.",
        )

    if body.full_name is not None:
        admin_user.full_name = body.full_name
    if body.password is not None:
        admin_user.password_hash = hash_password(body.password)
    if body.is_active is not None:
        admin_user.is_active = body.is_active
        if not body.is_active:
            db.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.user_id == admin_user.id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=datetime.now(timezone.utc))
            )

    db.commit()
    db.refresh(admin_user)
    return UserResponse.model_validate(admin_user)
