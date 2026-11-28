"""Modular email provider interface and working development email simulator."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import SimulatedEmail


@dataclass(frozen=True)
class EmailDispatchResult:
    email_id: str
    recipient_email: str
    subject: str
    status: str
    provider: str
    idempotent_replay: bool = False


class EmailProvider(ABC):
    """Abstract interface for sending vendor communications."""

    @abstractmethod
    def send(
        self,
        db: Session,
        recipient_email: str,
        subject: str,
        body: str,
        *,
        vendor_id: str | None = None,
        invoice_ids: list[str] | None = None,
        approval_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> EmailDispatchResult:
        raise NotImplementedError


class SimulatedEmailProvider(EmailProvider):
    """Persists outbound emails in simulated_emails for safe local testing & audit."""

    def send(
        self,
        db: Session,
        recipient_email: str,
        subject: str,
        body: str,
        *,
        vendor_id: str | None = None,
        invoice_ids: list[str] | None = None,
        approval_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> EmailDispatchResult:
        if idempotency_key:
            existing = db.scalar(
                select(SimulatedEmail).where(SimulatedEmail.idempotency_key == idempotency_key)
            )
            if existing:
                return EmailDispatchResult(
                    email_id=existing.id,
                    recipient_email=existing.recipient_email,
                    subject=existing.subject,
                    status=existing.status,
                    provider="simulator",
                    idempotent_replay=True,
                )

        record = SimulatedEmail(
            recipient_email=recipient_email,
            subject=subject,
            body=body,
            vendor_id=vendor_id,
            invoice_ids=",".join(invoice_ids) if invoice_ids else None,
            approval_id=approval_id,
            idempotency_key=idempotency_key,
            status="sent_simulated",
        )
        db.add(record)
        db.flush()

        return EmailDispatchResult(
            email_id=record.id,
            recipient_email=record.recipient_email,
            subject=record.subject,
            status=record.status,
            provider="simulator",
            idempotent_replay=False,
        )


def get_email_provider() -> EmailProvider:
    return SimulatedEmailProvider()
