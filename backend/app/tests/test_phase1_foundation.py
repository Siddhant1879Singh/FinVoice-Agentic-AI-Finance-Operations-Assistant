"""Phase 1 tests: database seeding, auth, RBAC, and CRUD endpoints."""

from sqlalchemy import func, select

from app.database.models import Invoice, Payment, PurchaseOrder, Vendor
from app.tests.conftest import auth_headers_for_role


def test_seed_counts(db_session):
    assert db_session.scalar(select(func.count(Vendor.id))) >= 20
    assert db_session.scalar(select(func.count(Invoice.id))) >= 100
    assert db_session.scalar(select(func.count(PurchaseOrder.id))) >= 50
    assert db_session.scalar(select(func.count(Payment.id))) >= 20


def test_health_and_auth_flow(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    # Unauthenticated access to protected route fails
    unauth = client.get("/api/invoices")
    assert unauth.status_code == 401

    # Login with seeded manager credentials
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "manager@finvoice.ai", "password": "Manager@1234"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["role"] == "finance_manager"

    logout_resp = client.post("/api/auth/logout", headers=headers)
    assert logout_resp.status_code == 200

    # Revoked token is rejected
    after_logout = client.get("/api/auth/me", headers=headers)
    assert after_logout.status_code == 401


def test_invoices_and_vendors_crud(client, db_session):
    headers = auth_headers_for_role(db_session, "analyst@finvoice.ai")

    inv_list = client.get("/api/invoices?min_days_overdue=30", headers=headers)
    assert inv_list.status_code == 200
    data = inv_list.json()
    assert data["meta"]["total"] > 0
    assert all(item["days_overdue"] >= 30 for item in data["items"])

    inv_detail = client.get("/api/invoices/INV-1001", headers=headers)
    assert inv_detail.status_code == 200
    assert inv_detail.json()["invoice_number"] == "INV-1001"

    vendors = client.get("/api/vendors?search=Acme", headers=headers)
    assert vendors.status_code == 200
    assert vendors.json()["meta"]["total"] >= 1
