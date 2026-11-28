"""Human-in-the-loop approval API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import ResourceNotFoundError
from app.core.security import get_current_user
from app.database.models import Approval, User
from app.database.session import get_db
from app.schemas.finance import ApprovalDecisionRequest, ApprovalResponse
from app.services.approval_service import approve_and_execute, reject_approval

router = APIRouter(prefix="/api/approvals", tags=["Approvals"])


def _serialize_approval(app_row: Approval) -> ApprovalResponse:
    return ApprovalResponse(
        id=app_row.id,
        requested_by=app_row.requested_by,
        requester_name=app_row.requester.name if app_row.requester else None,
        operation_type=app_row.operation_type,
        resource_type=app_row.resource_type,
        resource_id=app_row.resource_id,
        payload=app_row.payload,
        approval_status=app_row.approval_status,
        approved_by=app_row.approved_by,
        approver_name=app_row.approver.name if app_row.approver else None,
        resolution_note=app_row.resolution_note,
        expires_at=app_row.expires_at,
        resolved_at=app_row.resolved_at,
        created_at=app_row.created_at,
    )


@router.get("", response_model=list[ApprovalResponse])
def list_approvals(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    stmt = select(Approval).options(joinedload(Approval.requester), joinedload(Approval.approver))
    if status_filter:
        stmt = stmt.where(Approval.approval_status == status_filter)
    rows = db.execute(stmt.order_by(Approval.created_at.desc())).unique().scalars().all()
    return [_serialize_approval(r) for r in rows]


@router.get("/{approval_id}", response_model=ApprovalResponse)
def get_approval(
    approval_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    row = (
        db.execute(
            select(Approval)
            .where(Approval.id == approval_id)
            .options(joinedload(Approval.requester), joinedload(Approval.approver))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not row:
        raise ResourceNotFoundError("Approval", approval_id)
    return _serialize_approval(row)


@router.post("/{approval_id}/approve")
def approve_request(
    approval_id: str,
    body: ApprovalDecisionRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = approve_and_execute(
        db,
        approval_id=approval_id,
        approver=current_user,
        note=body.note if body else None,
    )
    db.commit()
    return result


@router.post("/{approval_id}/reject", response_model=ApprovalResponse)
def reject_request(
    approval_id: str,
    body: ApprovalDecisionRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = reject_approval(
        db,
        approval_id=approval_id,
        approver=current_user,
        note=body.note if body else None,
    )
    db.commit()
    db.refresh(row)
    return _serialize_approval(row)
