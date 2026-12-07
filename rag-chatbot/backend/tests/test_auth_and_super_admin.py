"""Phase 2 end-to-end tests: JWT auth, refresh rotation, RBAC, and Super Admin APIs."""

from __future__ import annotations

import uuid

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.deps import TenantAuthContext, require_company_admin, require_company_customer
from app.core.security import hash_password
from app.db.models import Company, User, UserRole
from app.db.session import SessionLocal
from app.main import app


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def phase2_env():
    """Provision a temporary Super Admin and clean up all test companies/users afterward."""
    tag = uuid.uuid4().hex[:8]
    super_email = f"super-{tag}@platform.local"
    super_password = "SuperSecretPassword123!"
    created_company_ids: list[uuid.UUID] = []

    with SessionLocal() as db:
        super_admin = User(
            company_id=None,
            email=super_email,
            password_hash=hash_password(super_password),
            full_name="Phase2 Super Admin",
            role=UserRole.SUPER_ADMIN,
            is_active=True,
        )
        db.add(super_admin)
        db.commit()
        super_admin_id = super_admin.id

    with TestClient(app) as client:
        yield {
            "client": client,
            "tag": tag,
            "super_email": super_email,
            "super_password": super_password,
            "super_admin_id": super_admin_id,
            "created_company_ids": created_company_ids,
        }

    with SessionLocal() as db:
        if created_company_ids:
            db.execute(delete(Company).where(Company.id.in_(created_company_ids)))
        db.execute(delete(User).where(User.id == super_admin_id))
        db.commit()


def test_super_admin_company_and_multi_admin_provisioning(phase2_env):
    client: TestClient = phase2_env["client"]
    tag: str = phase2_env["tag"]
    created_company_ids: list[uuid.UUID] = phase2_env["created_company_ids"]

    # 1. Super Admin login + /auth/me
    login_res = client.post(
        "/auth/login",
        json={"email": phase2_env["super_email"], "password": phase2_env["super_password"]},
    )
    assert login_res.status_code == 200
    super_tokens = login_res.json()
    assert super_tokens["user"]["role"] == "super_admin"
    assert super_tokens["company"] is None
    super_headers = _auth_header(super_tokens["access_token"])

    me_res = client.get("/auth/me", headers=super_headers)
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == phase2_env["super_email"]

    # 2. Super Admin creates two companies
    slug_a = f"acme-{tag}"
    slug_b = f"beta-{tag}"
    res_a = client.post(
        "/super-admin/companies",
        headers=super_headers,
        json={
            "name": "Acme Support",
            "slug": slug_a,
            "welcome_message": "Welcome to Acme!",
            "primary_color": "#2563EB",
        },
    )
    assert res_a.status_code == 201
    comp_a = res_a.json()
    created_company_ids.append(uuid.UUID(comp_a["id"]))
    assert comp_a["chat_url_path"] == f"/c/{slug_a}"

    # Duplicate slug rejected with 409
    dup_res = client.post(
        "/super-admin/companies",
        headers=super_headers,
        json={"name": "Acme Dup", "slug": slug_a},
    )
    assert dup_res.status_code == 409

    res_b = client.post(
        "/super-admin/companies",
        headers=super_headers,
        json={"name": "Beta Helpdesk", "slug": slug_b},
    )
    assert res_b.status_code == 201
    comp_b = res_b.json()
    created_company_ids.append(uuid.UUID(comp_b["id"]))

    # 3. Super Admin adds MULTIPLE admins to Company A and one admin to Company B
    admin_a1_res = client.post(
        f"/super-admin/companies/{comp_a['id']}/admins",
        headers=super_headers,
        json={
            "email": f"admin1-{tag}@acme.com",
            "password": "AdminPassword123!",
            "full_name": "Acme Admin 1",
        },
    )
    assert admin_a1_res.status_code == 201
    admin_a1 = admin_a1_res.json()

    admin_a2_res = client.post(
        f"/super-admin/companies/{comp_a['id']}/admins",
        headers=super_headers,
        json={
            "email": f"admin2-{tag}@acme.com",
            "password": "AdminPassword123!",
            "full_name": "Acme Admin 2",
        },
    )
    assert admin_a2_res.status_code == 201
    admin_a2 = admin_a2_res.json()

    list_admins_res = client.get(
        f"/super-admin/companies/{comp_a['id']}/admins",
        headers=super_headers,
    )
    assert list_admins_res.status_code == 200
    assert {a["id"] for a in list_admins_res.json()["admins"]} == {
        admin_a1["id"],
        admin_a2["id"],
    }

    # Company list reflects admin_count == 2 for Acme
    list_comp_res = client.get("/super-admin/companies", headers=super_headers)
    assert list_comp_res.status_code == 200
    acme_summary = next(c for c in list_comp_res.json()["companies"] if c["id"] == comp_a["id"])
    assert acme_summary["admin_count"] == 2

    # 4. Company Admin logs in and CANNOT call Super Admin endpoints
    admin_login = client.post(
        "/auth/login",
        json={"email": f"admin1-{tag}@acme.com", "password": "AdminPassword123!"},
    )
    assert admin_login.status_code == 200
    admin_tokens = admin_login.json()
    assert admin_tokens["user"]["role"] == "admin"
    assert admin_tokens["company"]["slug"] == slug_a

    forbidden = client.get(
        "/super-admin/companies",
        headers=_auth_header(admin_tokens["access_token"]),
    )
    assert forbidden.status_code == 403

    # 5. Deactivating an admin immediately revokes their refresh token
    deact = client.patch(
        f"/super-admin/admins/{admin_a1['id']}",
        headers=super_headers,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    refresh_after_deact = client.post(
        "/auth/refresh",
        json={"refresh_token": admin_tokens["refresh_token"]},
    )
    assert refresh_after_deact.status_code == 401


def test_zero_login_visitor_session_and_token_rotation(phase2_env):
    client: TestClient = phase2_env["client"]
    tag: str = phase2_env["tag"]
    created_company_ids: list[uuid.UUID] = phase2_env["created_company_ids"]

    super_login = client.post(
        "/auth/login",
        json={"email": phase2_env["super_email"], "password": phase2_env["super_password"]},
    ).json()
    super_headers = _auth_header(super_login["access_token"])

    slug_a = f"shopa-{tag}"
    slug_b = f"shopb-{tag}"
    comp_a = client.post(
        "/super-admin/companies",
        headers=super_headers,
        json={"name": "Shop A", "slug": slug_a},
    ).json()
    comp_b = client.post(
        "/super-admin/companies",
        headers=super_headers,
        json={"name": "Shop B", "slug": slug_b},
    ).json()
    created_company_ids.extend([uuid.UUID(comp_a["id"]), uuid.UUID(comp_b["id"])])

    # Public branding discovery works
    pub = client.get(f"/c/{slug_a}/public")
    assert pub.status_code == 200
    assert pub.json()["name"] == "Shop A"

    # Zero-login anonymous visitor session creation works with empty body
    vis_a = client.post(f"/c/{slug_a}/visitor")
    assert vis_a.status_code == 201
    tokens_a = vis_a.json()
    assert tokens_a["user"]["role"] == "customer"
    assert tokens_a["company"]["slug"] == slug_a
    assert tokens_a["user"]["full_name"].startswith("Visitor #")

    # Separate visitor on Shop B works independently
    vis_b = client.post(f"/c/{slug_b}/visitor", json={"display_name": "Guest Ali"})
    assert vis_b.status_code == 201
    assert vis_b.json()["user"]["full_name"] == "Guest Ali"
    assert vis_b.json()["company"]["slug"] == slug_b

    old_refresh = tokens_a["refresh_token"]

    # Refresh token rotation issues new token and revokes the old one
    rotated = client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert rotated.status_code == 200
    new_refresh = rotated.json()["refresh_token"]
    assert new_refresh != old_refresh

    replay = client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert replay.status_code == 401

    # Logout revokes the new refresh token
    out = client.post("/auth/logout", json={"refresh_token": new_refresh})
    assert out.status_code == 200
    after_logout = client.post("/auth/refresh", json={"refresh_token": new_refresh})
    assert after_logout.status_code == 401

    # Deactivating company hides public page and blocks new visitor sessions
    client.patch(
        f"/super-admin/companies/{comp_b['id']}",
        headers=super_headers,
        json={"is_active": False},
    )
    assert client.get(f"/c/{slug_b}/public").status_code == 404
    assert client.post(f"/c/{slug_b}/visitor").status_code == 404


def test_rbac_dependencies_block_wrong_roles_and_tenants(phase2_env):
    """Verify require_company_admin and require_company_customer enforce role + tenant."""
    client: TestClient = phase2_env["client"]
    tag: str = phase2_env["tag"]
    created_company_ids: list[uuid.UUID] = phase2_env["created_company_ids"]

    super_tokens = client.post(
        "/auth/login",
        json={"email": phase2_env["super_email"], "password": phase2_env["super_password"]},
    ).json()
    super_headers = _auth_header(super_tokens["access_token"])

    slug_a = f"rbac-a-{tag}"
    slug_b = f"rbac-b-{tag}"
    comp_a = client.post(
        "/super-admin/companies",
        headers=super_headers,
        json={"name": "RBAC A", "slug": slug_a},
    ).json()
    comp_b = client.post(
        "/super-admin/companies",
        headers=super_headers,
        json={"name": "RBAC B", "slug": slug_b},
    ).json()
    created_company_ids.extend([uuid.UUID(comp_a["id"]), uuid.UUID(comp_b["id"])])

    client.post(
        f"/super-admin/companies/{comp_a['id']}/admins",
        headers=super_headers,
        json={"email": f"adm-{tag}@a.com", "password": "AdminPassword123!", "full_name": "Adm A"},
    )
    admin_tokens = client.post(
        "/auth/login",
        json={"email": f"adm-{tag}@a.com", "password": "AdminPassword123!"},
    ).json()
    cust_a_tokens = client.post(f"/c/{slug_a}/visitor").json()

    probe_app = FastAPI()

    @probe_app.get("/probe/admin")
    def probe_admin(ctx: TenantAuthContext = Depends(require_company_admin)):
        return {"company_id": str(ctx.company.id), "role": ctx.user.role}

    @probe_app.get("/probe/c/{slug}")
    def probe_customer(ctx: TenantAuthContext = Depends(require_company_customer)):
        return {"company_id": str(ctx.company.id), "user_id": str(ctx.user.id)}

    with TestClient(probe_app) as probe:
        # Company admin passes /probe/admin; super_admin & customer get 403!
        assert probe.get("/probe/admin", headers=_auth_header(admin_tokens["access_token"])).status_code == 200
        assert probe.get("/probe/admin", headers=super_headers).status_code == 403
        assert probe.get("/probe/admin", headers=_auth_header(cust_a_tokens["access_token"])).status_code == 403

        # Customer A passes /probe/c/{slug_a}, blocked from /probe/c/{slug_b}!
        assert probe.get(f"/probe/c/{slug_a}", headers=_auth_header(cust_a_tokens["access_token"])).status_code == 200
        assert probe.get(f"/probe/c/{slug_b}", headers=_auth_header(cust_a_tokens["access_token"])).status_code == 403
        # Admin & super_admin cannot hit customer endpoint
        assert probe.get(f"/probe/c/{slug_a}", headers=_auth_header(admin_tokens["access_token"])).status_code == 403
        assert probe.get(f"/probe/c/{slug_a}", headers=super_headers).status_code == 403
