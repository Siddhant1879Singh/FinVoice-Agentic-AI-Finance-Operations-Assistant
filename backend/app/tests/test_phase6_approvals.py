"""Phase 6 tests: human-in-the-loop approvals, expiry, tampering, RBAC, and workflow resumption."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest

from app.agents.graph import run_finvoice_workflow
from app.core.errors import FinVoiceError, PermissionDeniedError
from app.database.models import Approval, AuditLog, Invoice, Payment, SimulatedEmail, User
from app.services.approval_service import approve_and_execute, reject_approval
from sqlalchemy import select


def test_email_approval_and_rejection_lifecycle(db_session):
    analyst = db_session.get(User, "user-analyst-001")
    manager = db_session.get(User, "user-mgr-001")
    viewer = db_session.get(User, "user-viewer-001")

    wf = run_finvoice_workflow(
        db_session,
        user_id=analyst.id,
        user_role=analyst.role,
        user_request="Find all overdue invoices from Acme Technologies and prepare a reminder email.",
    )
    approval_id = wf["approval_request"]["approval_id"]

    # Viewer cannot approve
    with pytest.raises(PermissionDeniedError):
        approve_and_execute(db_session, approval_id=approval_id, approver=viewer)

    # Manager approves -> simulated email sent & audit logged
    res = approve_and_execute(db_session, approval_id=approval_id, approver=manager, note="Approved reminder")
    assert res["approval_status"] == "approved"
    assert res["execution_result"]["status"] == "sent_simulated"
    assert db_session.get(SimulatedEmail, res["execution_result"]["email_id"]) is not None

    # Stale approval cannot be reused
    with pytest.raises(FinVoiceError):
        approve_and_execute(db_session, approval_id=approval_id, approver=manager)

    # Rejection workflow prevents execution
    wf2 = run_finvoice_workflow(
        db_session,
        user_id=analyst.id,
        user_role=analyst.role,
        user_request="Find all overdue invoices from Acme Technologies and prepare a reminder email.",
    )
    app2_id = wf2["approval_request"]["approval_id"]
    rejected = reject_approval(db_session, approval_id=app2_id, approver=manager, note="Not needed")
    assert rejected.approval_status == "rejected"


def test_payment_approval_rbac_expiry_and_tamper_protection(db_session):
    analyst = db_session.get(User, "user-analyst-001")
    manager = db_session.get(User, "user-mgr-001")

    wf = run_finvoice_workflow(
        db_session,
        user_id=analyst.id,
        user_role=analyst.role,
        user_request="Approve payment for invoice INV-1005.",
    )
    assert wf["task_status"] == "awaiting_approval"
    app_id = wf["approval_request"]["approval_id"]

    # Analyst cannot approve a payment (requires Finance Manager or Admin)
    with pytest.raises(PermissionDeniedError):
        approve_and_execute(db_session, approval_id=app_id, approver=analyst)

    # Tampering with payload amount is detected & blocked
    app_row = db_session.get(Approval, app_id)
    original_payload = dict(app_row.payload)
    app_row.payload = {**original_payload, "amount": "999999.00"}
    db_session.flush()
    with pytest.raises(FinVoiceError):
        approve_and_execute(db_session, approval_id=app_id, approver=manager)

    # Create fresh payment approval and test expiration
    wf_exp = run_finvoice_workflow(
        db_session,
        user_id=analyst.id,
        user_role=analyst.role,
        user_request="Approve payment for invoice INV-1005.",
    )
    exp_id = wf_exp["approval_request"]["approval_id"]
    exp_row = db_session.get(Approval, exp_id)
    exp_row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.flush()
    with pytest.raises(FinVoiceError):
        approve_and_execute(db_session, approval_id=exp_id, approver=manager)

    # Valid manager approval executes simulated payment & updates invoice
    wf_ok = run_finvoice_workflow(
        db_session,
        user_id=analyst.id,
        user_role=analyst.role,
        user_request="Approve payment for invoice INV-1005.",
    )
    ok_id = wf_ok["approval_request"]["approval_id"]
    res = approve_and_execute(db_session, approval_id=ok_id, approver=manager, note="Cleared")
    assert res["execution_result"]["is_simulated"] is True
    assert res["execution_result"]["invoice_status"] == "paid"
    inv_1005 = db_session.scalar(select(Invoice).where(Invoice.invoice_number == "INV-1005"))
    assert inv_1005.status == "paid"
