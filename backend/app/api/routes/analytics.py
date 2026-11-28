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
    EvaluationRun,
    Invoice,
    Payment,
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

    fmt = lambda d: {k: str(v.quantize(Decimal("0.01"))) for k, v in sorted(d.items())}
    return {
        "total_invoices": len(invoices),
        "pending_approvals": pending_approvals,
        "outstanding_by_currency": fmt(outstanding_by_currency),
        "overdue_by_currency": fmt(overdue_by_currency),
        "payments_this_month_by_currency": fmt(payments_this_month),
        "status_distribution": [{"status": k, "count": v} for k, v in status_dist.items()],
        "outstanding_by_vendor": top_vendors,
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
