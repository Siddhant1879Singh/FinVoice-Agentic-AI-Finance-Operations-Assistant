"""Deterministic compliance and authorization policy engine (never LLM-decided)."""

from dataclasses import dataclass
from decimal import Decimal

from app.core.config import get_settings
from app.core.security import UserRole
from app.database.models import Invoice


@dataclass(frozen=True)
class PolicyEvaluation:
    allowed: bool
    requires_approval: bool
    required_approver_roles: tuple[str, ...]
    flags: tuple[str, ...]
    reason: str


PAYMENT_APPROVER_ROLES = (UserRole.ADMIN.value, UserRole.FINANCE_MANAGER.value)
EMAIL_APPROVER_ROLES = (
    UserRole.ADMIN.value,
    UserRole.FINANCE_MANAGER.value,
    UserRole.FINANCE_ANALYST.value,
)

# Role thresholds aligned with enterprise finance controls:
# > ₹1,00,000 (1 lakh) or > $1,500 requires Finance Manager or Admin approval;
# all simulated payments require explicit HITL approval unless explicitly configured otherwise.
HIGH_VALUE_THRESHOLD_INR = Decimal("100000.00")
HIGH_VALUE_THRESHOLD_USD = Decimal("1500.00")


def can_request_operation(user_role: str, operation_type: str) -> bool:
    """Verify whether the caller's role is permitted to initiate an operation."""
    if user_role == UserRole.VIEWER.value:
        return False
    if operation_type in {"execute_payment", "send_email", "invoice_status_change", "vendor_update"}:
        return user_role in {
            UserRole.ADMIN.value,
            UserRole.FINANCE_MANAGER.value,
            UserRole.FINANCE_ANALYST.value,
        }
    return True


def can_approve_operation(user_role: str, operation_type: str, payload: dict) -> tuple[bool, str]:
    """Deterministic check for whether a user role can approve/reject a specific request."""
    if user_role == UserRole.VIEWER.value:
        return False, "Viewer role cannot approve financial operations."

    if operation_type == "execute_payment":
        amount = Decimal(str(payload.get("amount", "0")))
        currency = str(payload.get("currency", "INR")).upper()
        if user_role not in PAYMENT_APPROVER_ROLES:
            return False, (
                f"Role '{user_role}' cannot approve payments. Requires Finance Manager or Admin "
                f"(requested {currency} {amount})."
            )
        return True, "Authorized for payment approval."

    if operation_type in {"send_email", "invoice_status_change", "vendor_update"}:
        if user_role not in EMAIL_APPROVER_ROLES:
            return False, f"Role '{user_role}' is not authorized to approve '{operation_type}'."
        return True, "Authorized."

    return user_role == UserRole.ADMIN.value, "Requires Admin role."


def evaluate_payment_compliance(invoice: Invoice, amount: Decimal, user_role: str) -> PolicyEvaluation:
    """Check reconciliation status, vendor status, duplicate flags, and approval limits."""
    settings = get_settings()
    flags: list[str] = []

    if not can_request_operation(user_role, "execute_payment"):
        return PolicyEvaluation(
            allowed=False,
            requires_approval=True,
            required_approver_roles=PAYMENT_APPROVER_ROLES,
            flags=("UNAUTHORIZED_ROLE",),
            reason=f"Role '{user_role}' is not allowed to initiate payment requests.",
        )

    if invoice.status == "paid":
        return PolicyEvaluation(
            allowed=False,
            requires_approval=False,
            required_approver_roles=(),
            flags=("ALREADY_PAID",),
            reason=f"Invoice {invoice.invoice_number} is already paid.",
        )

    if invoice.vendor and invoice.vendor.status != "active":
        flags.append(f"VENDOR_STATUS_{invoice.vendor.status.upper()}")

    if invoice.reconciliation_status in {"mismatch", "quantity_mismatch", "missing_grn", "flagged_duplicate"}:
        flags.append(f"RECONCILIATION_{invoice.reconciliation_status.upper()}")

    currency = invoice.currency.upper()
    threshold = HIGH_VALUE_THRESHOLD_USD if currency == "USD" else HIGH_VALUE_THRESHOLD_INR
    auto_limit = Decimal(
        str(settings.auto_approve_limit_usd if currency == "USD" else settings.auto_approve_limit_inr)
    )

    if amount > threshold:
        flags.append("ABOVE_SINGLE_SIGNATORY_THRESHOLD")

    blocked = any(
        f.startswith("RECONCILIATION_") or f.startswith("VENDOR_STATUS_") for f in flags
    )
    if blocked:
        return PolicyEvaluation(
            allowed=False,
            requires_approval=True,
            required_approver_roles=PAYMENT_APPROVER_ROLES,
            flags=tuple(flags),
            reason=(
                f"Payment blocked pending discrepancy resolution: {', '.join(flags)}."
            ),
        )

    requires_hitl = amount > auto_limit
    return PolicyEvaluation(
        allowed=True,
        requires_approval=requires_hitl,
        required_approver_roles=PAYMENT_APPROVER_ROLES,
        flags=tuple(flags),
        reason=(
            f"Payment of {currency} {amount} requires Finance Manager/Admin approval."
            if requires_hitl
            else "Within configured auto-approval limit."
        ),
    )
