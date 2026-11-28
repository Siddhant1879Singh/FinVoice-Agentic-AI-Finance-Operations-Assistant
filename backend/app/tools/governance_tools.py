"""Finance policy RAG search, HITL approval creation, and audit logging tools."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any
import uuid

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import PermissionDeniedError
from app.database.models import Approval, AuditLog
from app.services.policy_engine import can_request_operation
from app.tools.base import RegisteredTool, tool_registry


class SearchFinancePoliciesInput(BaseModel):
    query: str
    category: str | None = None
    top_k: int = Field(default=4, ge=1, le=10)


class PolicyPassage(BaseModel):
    document_id: str
    document_title: str
    section_title: str | None = None
    content: str
    score: float
    version: int


class SearchFinancePoliciesOutput(BaseModel):
    query: str
    found: bool
    passages: list[PolicyPassage]


def handle_search_finance_policies(
    db: Session, params: SearchFinancePoliciesInput, _ctx: dict[str, Any]
) -> SearchFinancePoliciesOutput:
    # Uses the RAG hybrid retriever (implemented fully in Phase 4, graceful empty/keyword fallback here)
    try:
        from app.rag.retriever import search_policies

        results = search_policies(db, query=params.query, category=params.category, top_k=params.top_k)
        return SearchFinancePoliciesOutput(
            query=params.query,
            found=len(results) > 0,
            passages=[PolicyPassage(**r) for r in results],
        )
    except ImportError:
        return SearchFinancePoliciesOutput(query=params.query, found=False, passages=[])


class RequestApprovalInput(BaseModel):
    operation_type: str
    resource_type: str = "invoice"
    resource_id: str
    payload: dict[str, Any]
    conversation_id: str | None = None
    thread_id: str | None = None


class RequestApprovalOutput(BaseModel):
    approval_id: str
    approval_status: str
    operation_type: str
    resource_id: str
    payload_hash: str
    expires_at: str


def compute_payload_hash(operation_type: str, resource_id: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"operation_type": operation_type, "resource_id": resource_id, "payload": payload},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def handle_request_approval(
    db: Session, params: RequestApprovalInput, ctx: dict[str, Any]
) -> RequestApprovalOutput:
    user_id = ctx.get("user_id") or "user-analyst-001"
    user_role = ctx.get("user_role") or "finance_analyst"
    if not can_request_operation(user_role, params.operation_type):
        raise PermissionDeniedError(
            f"User role '{user_role}' cannot request operation '{params.operation_type}'."
        )

    settings = get_settings()
    payload_hash = compute_payload_hash(params.operation_type, params.resource_id, params.payload)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.approval_expiry_hours)
    idempotency_key = f"{params.operation_type}:{params.resource_id}:{payload_hash[:16]}:{uuid.uuid4().hex[:8]}"

    approval = Approval(
        requested_by=user_id,
        operation_type=params.operation_type,
        resource_type=params.resource_type,
        resource_id=params.resource_id,
        payload=params.payload,
        payload_hash=payload_hash,
        idempotency_key=idempotency_key,
        conversation_id=params.conversation_id or ctx.get("conversation_id"),
        thread_id=params.thread_id,
        approval_status="pending",
        expires_at=expires_at,
    )
    db.add(approval)
    db.flush()

    db.add(
        AuditLog(
            user_id=user_id,
            action="approval_requested",
            resource_type="approval",
            resource_id=approval.id,
            details={
                "operation_type": params.operation_type,
                "target_resource": params.resource_id,
                "payload_hash": payload_hash,
            },
        )
    )
    db.flush()

    return RequestApprovalOutput(
        approval_id=approval.id,
        approval_status=approval.approval_status,
        operation_type=approval.operation_type,
        resource_id=approval.resource_id,
        payload_hash=payload_hash,
        expires_at=expires_at.isoformat(),
    )


class RecordAuditEventInput(BaseModel):
    action: str
    resource_type: str
    resource_id: str
    details: dict[str, Any] = Field(default_factory=dict)


class RecordAuditEventOutput(BaseModel):
    audit_id: str
    recorded: bool


def handle_record_audit_event(
    db: Session, params: RecordAuditEventInput, ctx: dict[str, Any]
) -> RecordAuditEventOutput:
    log = AuditLog(
        user_id=ctx.get("user_id"),
        action=params.action,
        resource_type=params.resource_type,
        resource_id=params.resource_id,
        details=params.details,
    )
    db.add(log)
    db.flush()
    return RecordAuditEventOutput(audit_id=log.id, recorded=True)


def register_governance_tools() -> None:
    tool_registry.register(
        RegisteredTool(
            name="search_finance_policies",
            description="Retrieve relevant financial policies, approval limits, and vendor contract rules.",
            is_write=False,
            input_schema=SearchFinancePoliciesInput,
            output_schema=SearchFinancePoliciesOutput,
            handler=handle_search_finance_policies,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="request_approval",
            description="Create a payload-bound human approval request for sensitive financial operations.",
            is_write=True,
            input_schema=RequestApprovalInput,
            output_schema=RequestApprovalOutput,
            handler=handle_request_approval,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="record_audit_event",
            description="Record an immutable audit log entry for financial or agent actions.",
            is_write=True,
            input_schema=RecordAuditEventInput,
            output_schema=RecordAuditEventOutput,
            handler=handle_record_audit_event,
        )
    )
