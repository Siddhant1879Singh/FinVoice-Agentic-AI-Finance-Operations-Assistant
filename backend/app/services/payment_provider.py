"""Modular payment provider interface and transactional simulated payment provider."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import FinVoiceError, ResourceNotFoundError
from app.database.models import Invoice, Payment


@dataclass(frozen=True)
class PaymentExecutionResult:
    payment_id: str
    invoice_id: str
    invoice_number: str
    amount: Decimal
    currency: str
    transaction_reference: str
    invoice_status: str
    provider: str
    is_simulated: bool = True
    idempotent_replay: bool = False


class PaymentProvider(ABC):
    """Abstract payment rail interface (never represent simulated transfers as real bank wires)."""

    @abstractmethod
    def execute_payment(
        self,
        db: Session,
        invoice_id: str,
        amount: Decimal | None = None,
        *,
        idempotency_key: str,
    ) -> PaymentExecutionResult:
        raise NotImplementedError


class SimulatedPaymentProvider(PaymentProvider):
    """Transactional payment simulator enforcing idempotency and exact Decimal arithmetic."""

    def execute_payment(
        self,
        db: Session,
        invoice_id: str,
        amount: Decimal | None = None,
        *,
        idempotency_key: str,
    ) -> PaymentExecutionResult:
        existing_payment = db.scalar(
            select(Payment).where(Payment.idempotency_key == idempotency_key)
        )
        if existing_payment:
            inv = db.get(Invoice, existing_payment.invoice_id)
            return PaymentExecutionResult(
                payment_id=existing_payment.id,
                invoice_id=existing_payment.invoice_id,
                invoice_number=inv.invoice_number if inv else existing_payment.invoice_id,
                amount=Decimal(str(existing_payment.amount)).quantize(Decimal("0.01")),
                currency=existing_payment.currency,
                transaction_reference=existing_payment.transaction_reference,
                invoice_status=inv.status if inv else "unknown",
                provider=existing_payment.provider,
                is_simulated=True,
                idempotent_replay=True,
            )

        invoice = (
            db.execute(
                select(Invoice).where(Invoice.id == invoice_id).options(joinedload(Invoice.payments))
            )
            .unique()
            .scalar_one_or_none()
        )
        if not invoice:
            raise ResourceNotFoundError("Invoice", invoice_id)

        paid_so_far = sum(
            (Decimal(str(p.amount)) for p in invoice.payments if p.status == "completed"),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))
        total_amount = Decimal(str(invoice.total_amount)).quantize(Decimal("0.01"))
        outstanding = (total_amount - paid_so_far).quantize(Decimal("0.01"))

        if outstanding <= Decimal("0.00") or invoice.status == "paid":
            raise FinVoiceError(
                f"Invoice {invoice.invoice_number} is already fully paid.",
                code="INVOICE_ALREADY_PAID",
                status_code=409,
            )

        pay_amount = (
            Decimal(str(amount)).quantize(Decimal("0.01")) if amount is not None else outstanding
        )
        if pay_amount <= Decimal("0.00"):
            raise FinVoiceError("Payment amount must be positive.", code="INVALID_AMOUNT", status_code=400)
        if pay_amount > outstanding:
            raise FinVoiceError(
                f"Payment amount {pay_amount} exceeds outstanding balance {outstanding}.",
                code="OVERPAYMENT_BLOCKED",
                status_code=400,
            )

        tx_ref = f"SIM-PAY-{uuid.uuid4().hex[:12].upper()}"
        payment = Payment(
            invoice_id=invoice.id,
            amount=pay_amount,
            currency=invoice.currency,
            payment_date=date.today(),
            transaction_reference=tx_ref,
            idempotency_key=idempotency_key,
            provider="simulator",
            status="completed",
        )
        db.add(payment)

        new_outstanding = (outstanding - pay_amount).quantize(Decimal("0.01"))
        invoice.status = "paid" if new_outstanding == Decimal("0.00") else "partially_paid"
        db.flush()

        return PaymentExecutionResult(
            payment_id=payment.id,
            invoice_id=invoice.id,
            invoice_number=invoice.invoice_number,
            amount=pay_amount,
            currency=invoice.currency,
            transaction_reference=tx_ref,
            invoice_status=invoice.status,
            provider="simulator",
            is_simulated=True,
            idempotent_replay=False,
        )


def get_payment_provider() -> PaymentProvider:
    return SimulatedPaymentProvider()
