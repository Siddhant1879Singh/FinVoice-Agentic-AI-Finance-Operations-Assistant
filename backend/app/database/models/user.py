"""User ORM model."""

from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, generate_uuid


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="finance_analyst")

    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")
    requested_approvals = relationship(
        "Approval", foreign_keys="Approval.requested_by", back_populates="requester"
    )
    approved_approvals = relationship(
        "Approval", foreign_keys="Approval.approved_by", back_populates="approver"
    )
    audit_logs = relationship("AuditLog", back_populates="user")

    __table_args__ = (Index("ix_users_email", "email"), Index("ix_users_role", "role"))
