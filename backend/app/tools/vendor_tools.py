"""Vendor lookup and profile tools."""

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.routes.vendors import _build_vendor_detail
from app.core.errors import ResourceNotFoundError
from app.database.models import Invoice, Vendor
from app.tools.base import RegisteredTool, tool_registry


class SearchVendorsInput(BaseModel):
    query: str | None = None
    status: str | None = None
    limit: int = Field(default=20, ge=1, le=100)


class SearchVendorsOutput(BaseModel):
    count: int
    vendors: list[dict[str, Any]]


def handle_search_vendors(db: Session, params: SearchVendorsInput, _ctx: dict[str, Any]) -> SearchVendorsOutput:
    stmt = select(Vendor).options(joinedload(Vendor.invoices).joinedload(Invoice.payments))
    if params.query:
        pat = f"%{params.query.strip()}%"
        stmt = stmt.where(
            or_(Vendor.name.ilike(pat), Vendor.contact_person.ilike(pat), Vendor.email.ilike(pat))
        )
    if params.status:
        stmt = stmt.where(Vendor.status == params.status)

    vendors = db.execute(stmt.order_by(Vendor.name.asc()).limit(params.limit)).unique().scalars().all()
    serialized = [_build_vendor_detail(v).model_dump(mode="json") for v in vendors]
    return SearchVendorsOutput(count=len(serialized), vendors=serialized)


class GetVendorDetailsInput(BaseModel):
    vendor_id_or_name: str


class GetVendorDetailsOutput(BaseModel):
    vendor: dict[str, Any]


def handle_get_vendor_details(
    db: Session, params: GetVendorDetailsInput, _ctx: dict[str, Any]
) -> GetVendorDetailsOutput:
    vendor = (
        db.execute(
            select(Vendor)
            .where(
                or_(
                    Vendor.id == params.vendor_id_or_name,
                    Vendor.name.ilike(f"%{params.vendor_id_or_name.strip()}%"),
                )
            )
            .options(joinedload(Vendor.invoices).joinedload(Invoice.payments))
        )
        .unique()
        .scalars()
        .first()
    )
    if not vendor:
        raise ResourceNotFoundError("Vendor", params.vendor_id_or_name)
    return GetVendorDetailsOutput(vendor=_build_vendor_detail(vendor).model_dump(mode="json"))


def register_vendor_tools() -> None:
    tool_registry.register(
        RegisteredTool(
            name="search_vendors",
            description="Search vendors by name, contact person, email, or status.",
            is_write=False,
            input_schema=SearchVendorsInput,
            output_schema=SearchVendorsOutput,
            handler=handle_search_vendors,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="get_vendor_details",
            description="Retrieve vendor contact info, status, and outstanding exposure.",
            is_write=False,
            input_schema=GetVendorDetailsInput,
            output_schema=GetVendorDetailsOutput,
            handler=handle_get_vendor_details,
        )
    )
