"""Analytics, dashboard KPIs, and agent observability API routes."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.services.finance_utils import compute_invoice_financials
from app.core.security import get_current_user
from app.database.models import (
    AgentExecution,
    Approval,
    AuditLog,
    CanonicalTransaction,
    EvaluationRun,
    GoodsReceipt,
    Invoice,
    MultiSourceReconciliationRun,
    Payment,
    PurchaseOrder,
    ReconciliationException,
    ReconciliationSourceRecord,
    ToolExecution,
    User,
)
from app.database.session import get_db

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Observability"])


@router.get("/overview")
def get_overview(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    today = date.today()
    invoices = (
        db.execute(select(Invoice).options(joinedload(Invoice.vendor), joinedload(Invoice.payments)))
        .unique()
        .scalars()
        .all()
    )
    payments = db.scalars(select(Payment).where(Payment.status == "completed")).all()
    pending_approvals = db.scalar(
        select(func.count(Approval.id)).where(Approval.approval_status == "pending")
    ) or 0

    outstanding_by_currency: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    overdue_by_currency: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    payments_this_month: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    status_dist: dict[str, int] = defaultdict(int)
    vendor_outstanding: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0.00"))

    for inv in invoices:
        status_dist[inv.status] += 1
        _, outstanding, days_overdue = compute_invoice_financials(inv, as_of=today)
        outstanding_by_currency[inv.currency] += outstanding
        if days_overdue > 0 and outstanding > Decimal("0.00"):
            overdue_by_currency[inv.currency] += outstanding
        if outstanding > Decimal("0.00"):
            v_name = inv.vendor.name if inv.vendor else inv.vendor_id
            vendor_outstanding[(v_name, inv.currency)] += outstanding

    for p in payments:
        if p.payment_date.year == today.year and p.payment_date.month == today.month:
            payments_this_month[p.currency] += Decimal(str(p.amount))

    recent_audit = db.scalars(select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(10)).all()
    top_vendors = [
        {
            "vendor_name": k[0],
            "currency": k[1],
            "outstanding": float(v.quantize(Decimal("0.01"))),
        }
        for k, v in sorted(vendor_outstanding.items(), key=lambda kv: kv[1], reverse=True)[:8]
    ]

    # Multi-source reconciliation operational metrics from latest run
    latest_run = db.scalar(
        select(MultiSourceReconciliationRun).order_by(MultiSourceReconciliationRun.created_at.desc()).limit(1)
    )
    open_exceptions_count = db.scalar(
        select(func.count(ReconciliationException.id)).where(ReconciliationException.review_status == "OPEN")
    ) or 0

    recon_summary: dict = {
        "has_run": latest_run is not None,
        "latest_run_id": latest_run.id if latest_run else None,
        "latest_run_name": latest_run.name if latest_run else None,
        "ledger_records": 0,
        "bank_transactions": 0,
        "invoice_records": 0,
        "reconciled_transactions": 0,
        "unmatched_transactions": 0,
        "pending_exceptions": open_exceptions_count,
        "total_canonical_value": "0.00",
        "matched_canonical_value": "0.00",
        "unresolved_canonical_value": "0.00",
        "reconciliation_success_rate": 0.0,
        "processing_time_ms": 0.0,
        "match_stage_distribution": [],
        "exception_breakdown": [],
        "ai_stats": {
            "provider_mode": latest_run.ai_provider_mode if latest_run else "MOCK",
            "model": latest_run.ai_model if latest_run else "N/A",
            "ai_matches": latest_run.ai_matches if latest_run else 0,
            "estimated_cost_usd": latest_run.ai_estimated_cost_usd if latest_run else 0.0,
        },
    }
    if latest_run:
        src_rows = db.scalars(
            select(ReconciliationSourceRecord).where(ReconciliationSourceRecord.run_id == latest_run.id)
        ).all()
        canon_rows = db.scalars(
            select(CanonicalTransaction).where(CanonicalTransaction.run_id == latest_run.id)
        ).all()
        exc_rows = db.scalars(
            select(ReconciliationException).where(ReconciliationException.run_id == latest_run.id)
        ).all()

        ledger_c = sum(1 for r in src_rows if r.source_type == "LEDGER")
        bank_c = sum(1 for r in src_rows if r.source_type == "BANK")
        inv_c = sum(1 for r in src_rows if r.source_type == "INVOICE")
        reconciled_c = sum(1 for c in canon_rows if c.reconciliation_status in {"FULLY_RECONCILED", "PARTIALLY_RECONCILED"})
        unmatched_c = sum(1 for c in canon_rows if c.reconciliation_status == "UNRESOLVED")
        total_c = len(canon_rows)
        success_rate = round((reconciled_c / total_c) * 100.0, 2) if total_c > 0 else 0.0

        exc_by_reason: dict[str, int] = defaultdict(int)
        for ex in exc_rows:
            exc_by_reason[ex.reason_code] += 1

        recon_summary.update({
            "ledger_records": ledger_c,
            "bank_transactions": bank_c,
            "invoice_records": inv_c,
            "reconciled_transactions": reconciled_c,
            "unmatched_transactions": unmatched_c,
            "total_canonical_value": str(Decimal(str(latest_run.total_canonical_value)).quantize(Decimal("0.01"))),
            "matched_canonical_value": str(Decimal(str(latest_run.matched_canonical_value)).quantize(Decimal("0.01"))),
            "unresolved_canonical_value": str(Decimal(str(latest_run.unresolved_canonical_value)).quantize(Decimal("0.01"))),
            "reconciliation_success_rate": success_rate,
            "processing_time_ms": latest_run.processing_time_ms,
            "match_stage_distribution": [
                {"stage": "Exact", "count": latest_run.exact_matches},
                {"stage": "Fuzzy Direct", "count": latest_run.fuzzy_matches},
                {"stage": "AI Verified", "count": latest_run.ai_matches},
                {"stage": "Superseded", "count": latest_run.superseded_count},
                {"stage": "Exceptions", "count": latest_run.exceptions_count},
            ],
            "exception_breakdown": [
                {"reason": k, "count": v} for k, v in sorted(exc_by_reason.items())
            ],
        })

    fmt = lambda d: {k: str(v.quantize(Decimal("0.01"))) for k, v in sorted(d.items())}
    return {
        "total_invoices": len(invoices),
        "pending_approvals": pending_approvals,
        "outstanding_by_currency": fmt(outstanding_by_currency),
        "overdue_by_currency": fmt(overdue_by_currency),
        "payments_this_month_by_currency": fmt(payments_this_month),
        "status_distribution": [{"status": k, "count": v} for k, v in status_dist.items()],
        "outstanding_by_vendor": top_vendors,
        "reconciliation": recon_summary,
        "recent_activity": [
            {
                "id": a.id,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "timestamp": a.timestamp,
                "details": a.details,
            }
            for a in recent_audit
        ],
    }


@router.get("/payments")
def get_payment_trends(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    payments = db.scalars(select(Payment).order_by(Payment.payment_date.asc())).all()
    monthly: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: Decimal("0.00")))
    for p in payments:
        if p.status != "completed":
            continue
        ym = p.payment_date.strftime("%Y-%m")
        monthly[ym][p.currency] += Decimal(str(p.amount))

    series = [
        {
            "month": ym,
            "INR": float(cur_map.get("INR", Decimal("0.00"))),
            "USD": float(cur_map.get("USD", Decimal("0.00"))),
        }
        for ym, cur_map in sorted(monthly.items())
    ]
    return {"series": series, "total_payments": len(payments)}


@router.get("/invoices")
def get_invoice_analytics(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    invoices = db.execute(select(Invoice).options(joinedload(Invoice.payments))).unique().scalars().all()
    today = date.today()
    aging = {"current": 0, "1_30_days": 0, "31_60_days": 0, "61_plus_days": 0}
    reconciliation_counts: dict[str, int] = defaultdict(int)

    for inv in invoices:
        reconciliation_counts[inv.reconciliation_status] += 1
        _, outstanding, days = compute_invoice_financials(inv, as_of=today)
        if outstanding <= Decimal("0.00"):
            continue
        if days <= 0:
            aging["current"] += 1
        elif days <= 30:
            aging["1_30_days"] += 1
        elif days <= 60:
            aging["31_60_days"] += 1
        else:
            aging["61_plus_days"] += 1

    return {
        "total_invoices": len(invoices),
        "aging_buckets": [{"bucket": k, "count": v} for k, v in aging.items()],
        "reconciliation_breakdown": [{"status": k, "count": v} for k, v in reconciliation_counts.items()],
    }


@router.get("/vendors")
def get_vendor_analytics(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    invoices = (
        db.execute(select(Invoice).options(joinedload(Invoice.vendor), joinedload(Invoice.payments)))
        .unique()
        .scalars()
        .all()
    )
    spend: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(
        lambda: {"invoiced": Decimal("0.00"), "paid": Decimal("0.00"), "outstanding": Decimal("0.00")}
    )
    for inv in invoices:
        v_name = inv.vendor.name if inv.vendor else inv.vendor_id
        paid, outstanding, _ = compute_invoice_financials(inv)
        bucket = spend[(v_name, inv.currency)]
        bucket["invoiced"] += Decimal(str(inv.total_amount))
        bucket["paid"] += paid
        bucket["outstanding"] += outstanding

    items = [
        {
            "vendor_name": k[0],
            "currency": k[1],
            "invoiced": float(v["invoiced"]),
            "paid": float(v["paid"]),
            "outstanding": float(v["outstanding"]),
        }
        for k, v in sorted(spend.items(), key=lambda kv: kv[1]["invoiced"], reverse=True)[:12]
    ]
    return {"vendors": items}


@router.get("/observability")
def get_observability_metrics(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    execs = (
        db.execute(
            select(AgentExecution)
            .options(joinedload(AgentExecution.tool_executions))
            .order_by(AgentExecution.created_at.desc())
            .limit(limit)
        )
        .unique()
        .scalars()
        .all()
    )
    tools = db.scalars(select(ToolExecution).order_by(ToolExecution.created_at.desc()).limit(200)).all()
    eval_runs = db.scalars(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(10)).all()

    total_tool_calls = len(tools)
    failed_tools = sum(1 for t in tools if t.status in {"failed", "blocked"})
    avg_exec_ms = round(
        (sum(e.execution_time for e in execs) / len(execs) * 1000.0) if execs else 0.0, 2
    )

    return {
        "summary": {
            "total_agent_executions": len(execs),
            "total_tool_calls": total_tool_calls,
            "failed_tool_calls": failed_tools,
            "avg_agent_duration_ms": avg_exec_ms,
        },
        "executions": [
            {
                "id": e.id,
                "conversation_id": e.conversation_id,
                "agent_name": e.agent_name,
                "task": e.task,
                "status": e.status,
                "execution_time_ms": round(e.execution_time * 1000.0, 2),
                "retry_count": e.retry_count,
                "token_usage": e.token_usage,
                "output_summary": e.output_summary,
                "error": e.error,
                "created_at": e.created_at,
                "tools": [
                    {
                        "id": t.id,
                        "tool_name": t.tool_name,
                        "status": t.status,
                        "execution_time_ms": round(t.execution_time * 1000.0, 2),
                        "error": t.error,
                    }
                    for t in e.tool_executions
                ],
            }
            for e in execs
        ],
        "recent_evaluations": [
            {
                "id": r.id,
                "name": r.name,
                "prompt_version": r.prompt_version,
                "model_name": r.model_name,
                "task_completion_rate": r.task_completion_rate,
                "financial_correctness": r.financial_correctness,
                "created_at": r.created_at,
            }
            for r in eval_runs
        ],
    }


@router.get("/audit-logs")
def list_audit_logs(
    resource_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    stmt = select(AuditLog).options(joinedload(AuditLog.user))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    logs = db.execute(stmt.order_by(AuditLog.timestamp.desc()).limit(limit)).unique().scalars().all()
    return {
        "count": len(logs),
        "items": [
            {
                "id": l.id,
                "user_id": l.user_id,
                "user_name": l.user.name if l.user else "System",
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "details": l.details,
                "timestamp": l.timestamp,
            }
            for l in logs
        ],
    }


@router.get("/purchase-orders")
def list_purchase_orders(
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    stmt = select(PurchaseOrder).options(
        joinedload(PurchaseOrder.vendor),
        joinedload(PurchaseOrder.items),
        joinedload(PurchaseOrder.goods_receipts),
    )
    if search:
        stmt = stmt.where(PurchaseOrder.po_number.ilike(f"%{search.strip()}%"))
    rows = db.execute(stmt.order_by(PurchaseOrder.order_date.desc()).limit(limit)).unique().scalars().all()
    return {
        "count": len(rows),
        "items": [
            {
                "id": po.id,
                "po_number": po.po_number,
                "vendor_name": po.vendor.name if po.vendor else po.vendor_id,
                "order_date": po.order_date.isoformat(),
                "total_amount": str(po.total_amount),
                "currency": po.currency,
                "status": po.status,
                "item_count": len(po.items),
                "grn_count": len(po.goods_receipts),
            }
            for po in rows
        ],
    }


@router.get("/goods-receipts")
def list_goods_receipts(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    rows = (
        db.execute(
            select(GoodsReceipt)
            .options(joinedload(GoodsReceipt.purchase_order).joinedload(PurchaseOrder.vendor))
            .order_by(GoodsReceipt.received_date.desc())
            .limit(limit)
        )
        .unique()
        .scalars()
        .all()
    )
    return {
        "count": len(rows),
        "items": [
            {
                "id": g.id,
                "receipt_number": g.receipt_number,
                "po_number": g.purchase_order.po_number if g.purchase_order else g.purchase_order_id,
                "vendor_name": g.purchase_order.vendor.name if g.purchase_order and g.purchase_order.vendor else "Unknown",
                "received_date": g.received_date.isoformat(),
                "received_quantity": str(g.received_quantity) if g.received_quantity is not None else "0",
                "status": g.status,
                "notes": g.notes,
            }
            for g in rows
        ],
    }
