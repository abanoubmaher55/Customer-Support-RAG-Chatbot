"""Bootstrap the initial platform Super Admin account (idempotent).

Usage (local venv):
    python -m scripts.seed_super_admin
    python -m scripts.seed_super_admin --email boss@example.com --password "StrongPassword123!" --name "Owner"

Usage (Docker Compose):
    docker compose exec backend python -m scripts.seed_super_admin
"""

from __future__ import annotations

import argparse

from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import hash_password
from app.db.models import User, UserRole
from app.db.session import SessionLocal


def seed_super_admin(
    *,
    email: str,
    password: str,
    full_name: str,
    update_password: bool = False,
) -> tuple[User, bool]:
    """Create the Super Admin if absent; returns (user, created)."""
    normalized_email = email.strip().lower()
    cleaned_name = full_name.strip()
    if not normalized_email or "@" not in normalized_email:
        raise ValueError("A valid email address is required for the Super Admin.")
    if len(password) < 8:
        raise ValueError("Super Admin password must be at least 8 characters long.")
    if not cleaned_name:
        raise ValueError("Super Admin full name must not be empty.")

    with SessionLocal() as db:
        existing = db.execute(
            select(User).where(
                User.company_id.is_(None),
                func.lower(User.email) == normalized_email,
            )
        ).scalar_one_or_none()

        if existing is not None:
            if update_password:
                existing.password_hash = hash_password(password)
                existing.full_name = cleaned_name
                existing.is_active = True
                db.commit()
                db.refresh(existing)
            return existing, False

        user = User(
            company_id=None,
            created_by=None,
            email=normalized_email,
            password_hash=hash_password(password),
            full_name=cleaned_name,
            role=UserRole.SUPER_ADMIN,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user, True


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update the initial Super Admin user.")
    parser.add_argument("--email", default=settings.super_admin_email)
    parser.add_argument("--password", default=settings.super_admin_password)
    parser.add_argument("--name", default=settings.super_admin_name)
    parser.add_argument(
        "--update-password",
        action="store_true",
        help="Update the password if this Super Admin email already exists.",
    )
    args = parser.parse_args()

    user, created = seed_super_admin(
        email=args.email,
        password=args.password,
        full_name=args.name,
        update_password=args.update_password,
    )
    if created:
        print(f"Created Super Admin: {user.email} (id={user.id})")
    elif args.update_password:
        print(f"Updated Super Admin password: {user.email} (id={user.id})")
    else:
        print(f"Super Admin already exists: {user.email} (id={user.id}) — nothing changed.")


if __name__ == "__main__":
    main()
