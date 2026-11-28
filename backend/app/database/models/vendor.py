"""Vendor ORM model."""

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, generate_uuid


class Vendor(Base, TimestampMixin):
    __tablename__ = "vendors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_person: Mapped[str] = mapped_column(String(150), nullable=False)
    tax_identifier: Mapped[str] = mapped_column(String(64), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    invoices = relationship("Invoice", back_populates="vendor", cascade="all, delete-orphan")
    purchase_orders = relationship(
        "PurchaseOrder", back_populates="vendor", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_vendors_name", "name"),
        Index("ix_vendors_status", "status"),
        Index("ix_vendors_tax_id", "tax_identifier"),
    )
