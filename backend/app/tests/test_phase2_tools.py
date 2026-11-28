"""Phase 2 tests: deterministic financial tools, reconciliation, duplicates, permissions, simulators."""

from decimal import Decimal
import pytest

from app.core.errors import ApprovalRequiredError, PermissionDeniedError
from app.services.payment_provider import SimulatedPaymentProvider
from app.tools import tool_registry


def test_all_17_tools_registered():
    expected = {
        "search_invoices",
        "get_invoice_details",
        "search_vendors",
        "get_vendor_details",
        "get_payment_history",
        "calculate_outstanding_balance",
        "get_overdue_invoices",
        "search_purchase_orders",
        "get_goods_receipts",
        "reconcile_invoice",
        "detect_duplicate_invoices",
        "generate_financial_summary",
        "search_finance_policies",
        "draft_email",
        "send_email",
        "request_approval",
        "record_audit_event",
    }
    assert expected.issubset(set(tool_registry.list_tools()))


def test_overdue_and_partial_payment_math(db_session):
    overdue_res = tool_registry.execute(
        db_session,
        "finance_agent",
        "get_overdue_invoices",
        {"min_days_overdue": 30},
    )
    assert overdue_res.success
    assert overdue_res.data["count"] >= 2

    # INV-1002 is 88500.00 with 40% (35400.00) paid => 53100.00 outstanding
    inv_1002 = next(
        (inv for inv in overdue_res.data["invoices"] if inv["invoice_number"] == "INV-1002"),
        None,
    )
    assert inv_1002 is not None
    assert Decimal(inv_1002["paid_amount"]) == Decimal("35400.00")
    assert Decimal(inv_1002["outstanding_amount"]) == Decimal("53100.00")
    assert inv_1002["days_overdue"] >= 30


def test_duplicate_detection(db_session):
    res = tool_registry.execute(
        db_session,
        "finance_agent",
        "detect_duplicate_invoices",
        {},
    )
    assert res.success
    assert res.data["confirmed_count"] >= 2
    assert res.data["potential_count"] >= 1


def test_three_way_reconciliation_variants(db_session):
    # Matched invoice INV-1005
    matched = tool_registry.execute(
        db_session,
        "invoice_agent",
        "reconcile_invoice",
        {"invoice_id_or_number": "INV-1005", "persist_record": False},
    )
    assert matched.success
    assert matched.data["match_status"] == "matched"
    assert matched.data["approved_for_payment"] is True

    # Missing GRN INV-1107
    missing_grn = tool_registry.execute(
        db_session,
        "invoice_agent",
        "reconcile_invoice",
        {"invoice_id_or_number": "INV-1107", "persist_record": False},
    )
    assert missing_grn.success
    assert missing_grn.data["match_status"] == "missing_grn"
    assert missing_grn.data["approved_for_payment"] is False

    # Quantity mismatch INV-1108
    qty_mismatch = tool_registry.execute(
        db_session,
        "invoice_agent",
        "reconcile_invoice",
        {"invoice_id_or_number": "INV-1108", "persist_record": False},
    )
    assert qty_mismatch.success
    assert qty_mismatch.data["match_status"] == "quantity_mismatch"
    assert qty_mismatch.data["approved_for_payment"] is False

    # Deliberately inconsistent INV-1106
    inconsistent = tool_registry.execute(
        db_session,
        "invoice_agent",
        "reconcile_invoice",
        {"invoice_id_or_number": "INV-1106", "persist_record": False},
    )
    assert inconsistent.success
    assert inconsistent.data["match_status"] == "mismatch"
    assert inconsistent.data["approved_for_payment"] is False


def test_tool_permission_boundaries_and_email_approval_gate(db_session):
    # Research agent must NOT be allowed to call send_email or request_approval
    with pytest.raises(PermissionDeniedError):
        tool_registry.execute(
            db_session,
            "research_agent",
            "send_email",
            {
                "recipient_email": "billing@acmetech.in",
                "subject": "Test",
                "body": "Body",
                "approval_id": "nonexistent",
            },
        )

    # Viewer role must NOT be allowed to trigger write tools
    with pytest.raises(PermissionDeniedError):
        tool_registry.execute(
            db_session,
            "compliance_agent",
            "request_approval",
            {
                "operation_type": "execute_payment",
                "resource_id": "inv-0005",
                "payload": {"amount": "125000.00"},
            },
            context={"user_id": "user-viewer-001", "user_role": "viewer"},
        )

    # send_email without approved approval fails
    app_res = tool_registry.execute(
        db_session,
        "communication_agent",
        "request_approval",
        {
            "operation_type": "send_email",
            "resource_type": "vendor",
            "resource_id": "vendor-001",
            "payload": {"recipient_email": "billing@acmetech.in"},
        },
        context={"user_id": "user-analyst-001", "user_role": "finance_analyst"},
    )
    assert app_res.success
    with pytest.raises(ApprovalRequiredError):
        tool_registry.execute(
            db_session,
            "communication_agent",
            "send_email",
            {
                "recipient_email": "billing@acmetech.in",
                "subject": "Reminder",
                "body": "Please pay.",
                "approval_id": app_res.data["approval_id"],
            },
            context={"user_id": "user-analyst-001", "user_role": "finance_analyst"},
        )


def test_simulated_payment_idempotency(db_session):
    provider = SimulatedPaymentProvider()
    res1 = provider.execute_payment(
        db_session,
        invoice_id="inv-0005",
        amount=Decimal("25000.00"),
        idempotency_key="test-idem-pay-001",
    )
    assert res1.is_simulated is True
    assert res1.invoice_status == "partially_paid"
    assert res1.idempotent_replay is False

    res2 = provider.execute_payment(
        db_session,
        invoice_id="inv-0005",
        amount=Decimal("25000.00"),
        idempotency_key="test-idem-pay-001",
    )
    assert res2.idempotent_replay is True
    assert res2.payment_id == res1.payment_id
