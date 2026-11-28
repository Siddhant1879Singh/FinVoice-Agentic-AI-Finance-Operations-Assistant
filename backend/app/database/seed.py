"""Reproducible synthetic financial database seeding for FinVoice."""

from datetime import date, timedelta
from decimal import Decimal
import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import UserRole, hash_password
from app.database.models import (
    GoodsReceipt,
    Invoice,
    InvoiceLineItem,
    Payment,
    PromptVersion,
    PurchaseOrder,
    PurchaseOrderItem,
    User,
    Vendor,
)

VENDOR_CATALOG = [
    ("Acme Technologies Pvt Ltd", "billing@acmetech.in", "Aarav Mehta", "27AABCA1234F1Z5", "Bengaluru, India", "INR"),
    ("Apex Cloud Systems", "ar@apexcloud.io", "Maya Lin", "US-94-3829104", "San Francisco, CA, USA", "USD"),
    ("Bharat Logistics Solutions", "accounts@bharatlogistics.in", "Rohan Kulkarni", "27AAACB8821K1Z2", "Mumbai, India", "INR"),
    ("Vertex Security Corp", "finance@vertexsec.com", "Elena Vance", "US-82-1940221", "Austin, TX, USA", "USD"),
    ("Kaveri Precision Manufacturing", "invoices@kaverimfg.in", "Priya Nair", "29AADCK4512L1Z8", "Chennai, India", "INR"),
    ("NorthStar Data Analytics", "billing@northstardata.com", "David Park", "US-45-8821345", "Seattle, WA, USA", "USD"),
    ("Surya Renewable Infra", "payables@suryainfra.in", "Vikram Joshi", "24AABCS9123P1Z1", "Ahmedabad, India", "INR"),
    ("Helios Semiconductor Ltd", "ar@heliossemi.com", "Sophia Chen", "US-77-3029182", "San Jose, CA, USA", "USD"),
    ("Indus Enterprise Software", "finance@indussoft.in", "Neha Sharma", "07AAACI6723M1Z9", "Gurugram, India", "INR"),
    ("Meridian Global Consulting", "billing@meridianglobal.com", "Marcus Wright", "US-61-4490123", "New York, NY, USA", "USD"),
    ("Deccan Office Supplies", "sales@deccansupplies.in", "Karthik Rao", "36AABCD5512R1Z4", "Hyderabad, India", "INR"),
    ("Cascade Network Hardware", "ar@cascadenet.io", "Liam O'Connor", "US-33-9012874", "Denver, CO, USA", "USD"),
    ("Triveni Packaging Co", "accounts@trivenipack.in", "Ananya Iyer", "27AABCT7734Q1Z6", "Pune, India", "INR"),
    ("Cobalt AI Infrastructure", "billing@cobaltai.dev", "Noah Patel", "US-55-6723109", "Boston, MA, USA", "USD"),
    ("Malabar Freight Carriers", "billing@malabarfreight.in", "Suresh Menon", "32AABCM3490E1Z3", "Kochi, India", "INR"),
    ("Quantum Legal Advisory", "invoices@quantumlegal.com", "Rachel Green", "US-19-2283910", "Chicago, IL, USA", "USD"),
    ("Vanguard Facility Services", "ar@vanguardfacility.in", "Deepak Verma", "07AABCV1198H1Z7", "New Delhi, India", "INR"),
    ("Stratos Telecom Group", "billing@stratostelecom.com", "Hannah Kim", "US-88-5512093", "Dallas, TX, USA", "USD"),
    ("Narmada Industrial Chemicals", "accounts@narmadachem.in", "Pooja Desai", "24AABCN8201J1Z0", "Vadodara, India", "INR"),
    ("Horizon Cloud Storage", "finance@horizonstorage.io", "Owen Brooks", "US-91-7382914", "Atlanta, GA, USA", "USD"),
    ("Ganga Print & Media", "billing@gangaprint.in", "Ritika Sen", "19AABCG6612N1Z2", "Kolkata, India", "INR"),
    ("Silverline Payroll Systems", "ar@silverlinepayroll.com", "Claire Bennett", "US-29-6102938", "Boston, MA, USA", "USD"),
]

LINE_ITEM_DESCRIPTIONS = [
    "Enterprise Cloud Compute Subscription",
    "Managed Kubernetes Cluster Support",
    "Annual Cybersecurity Audit & SOC Monitoring",
    "Hardware Server Rack Units (42U)",
    "Dedicated Fiber Leased Line Bandwidth",
    "Industrial Packaging Cartons & Pallets",
    "Freight & Last-Mile Logistics Services",
    "ERP License & Maintenance Renewal",
    "Database High-Availability Consulting",
    "Facility HVAC Preventive Maintenance",
]


def seed_database(db: Session, reference_date: date | None = None) -> dict[str, int]:
    """Populate deterministic, realistic financial dataset if empty."""
    existing_vendors = db.scalar(select(Vendor.id).limit(1))
    if existing_vendors:
        return {"seeded": 0, "reason": "Database already populated"}

    rng = random.Random(42)
    today = reference_date or date.today()

    # 1. Users covering all 4 RBAC roles
    users = [
        User(
            id="user-admin-001",
            name="Siddhant Singh",
            email="admin@finvoice.ai",
            password_hash=hash_password("Admin@1234"),
            role=UserRole.ADMIN.value,
        ),
        User(
            id="user-mgr-001",
            name="Anjali Kapoor",
            email="manager@finvoice.ai",
            password_hash=hash_password("Manager@1234"),
            role=UserRole.FINANCE_MANAGER.value,
        ),
        User(
            id="user-analyst-001",
            name="Rahul Verma",
            email="analyst@finvoice.ai",
            password_hash=hash_password("Analyst@1234"),
            role=UserRole.FINANCE_ANALYST.value,
        ),
        User(
            id="user-viewer-001",
            name="Meera Nair",
            email="viewer@finvoice.ai",
            password_hash=hash_password("Viewer@1234"),
            role=UserRole.VIEWER.value,
        ),
    ]
    db.add_all(users)

    # 2. Vendors (22 vendors)
    vendors: list[Vendor] = []
    vendor_currencies: dict[str, str] = {}
    for idx, (name, email, contact, tax_id, address, currency) in enumerate(VENDOR_CATALOG, start=1):
        vid = f"vendor-{idx:03d}"
        v = Vendor(
            id=vid,
            name=name,
            email=email,
            contact_person=contact,
            tax_identifier=tax_id,
            address=address,
            status="active" if idx != 21 else "on_hold",
        )
        vendors.append(v)
        vendor_currencies[vid] = currency
    db.add_all(vendors)
    db.flush()

    # 3. Purchase Orders (55 POs) + PO Items + Goods Receipts
    pos: list[PurchaseOrder] = []
    po_by_number: dict[str, PurchaseOrder] = {}
    for idx in range(1, 56):
        vendor = vendors[(idx - 1) % len(vendors)]
        currency = vendor_currencies[vendor.id]
        po_num = f"PO-{2000 + idx}"
        order_dt = today - timedelta(days=rng.randint(15, 110))
        qty = Decimal(str(rng.randint(2, 20)))
        unit_price = Decimal(str(rng.choice([1200, 2500, 4500, 8000, 15000]) if currency == "INR" else rng.choice([150, 320, 600, 1200])))
        line_total = (qty * unit_price).quantize(Decimal("0.01"))
        po = PurchaseOrder(
            id=f"po-{idx:03d}",
            po_number=po_num,
            vendor_id=vendor.id,
            order_date=order_dt,
            total_amount=line_total,
            currency=currency,
            status="fulfilled" if idx <= 48 else "open",
        )
        item = PurchaseOrderItem(
            purchase_order_id=po.id,
            description=LINE_ITEM_DESCRIPTIONS[idx % len(LINE_ITEM_DESCRIPTIONS)],
            quantity=qty,
            unit_price=unit_price,
            total=line_total,
        )
        po.items.append(item)
        # Omit GoodsReceipt for PO-2050..PO-2055 to test missing GRN scenarios
        if idx <= 49:
            grn_qty = qty if idx != 48 else (qty - Decimal("1"))
            grn = GoodsReceipt(
                receipt_number=f"GRN-{3000 + idx}",
                purchase_order_id=po.id,
                received_date=order_dt + timedelta(days=5),
                received_quantity=grn_qty,
                status="received" if idx != 48 else "partial",
                notes="Verified warehouse intake" if idx != 48 else "Short delivery by 1 unit",
            )
            po.goods_receipts.append(grn)
        pos.append(po)
        po_by_number[po_num] = po
    db.add_all(pos)
    db.flush()

    # Align key POs with canonical invoice subtotals so 3-way reconciliation passes in tests.
    # INV-1005: total=125000, tax=19067.80 → subtotal=105932.20
    po_by_number["PO-2003"].total_amount = Decimal("105932.20")
    po_by_number["PO-2003"].items[0].unit_price = Decimal("105932.20")
    po_by_number["PO-2003"].items[0].total = Decimal("105932.20")
    po_by_number["PO-2003"].items[0].quantity = Decimal("1.000")
    db.flush()

    # 4. Invoices (108 invoices covering all test categories)
    invoices: list[Invoice] = []
    payments: list[Payment] = []
    pay_counter = 1

    # Guarantee key canonical demo invoices for Acme Technologies (vendor-001) & INV-1005
    canonical_specs = [
        # (inv_num, vendor_idx, inv_days_ago, due_days_offset, total, tax, curr, status, paid_ratio, po_num)
        ("INV-1001", 0, 75, -45, Decimal("145000.00"), Decimal("22118.64"), "INR", "overdue", Decimal("0"), "PO-2001"),
        ("INV-1002", 0, 62, -32, Decimal("88500.00"), Decimal("13500.00"), "INR", "overdue", Decimal("0.40"), "PO-2023"),
        ("INV-1003", 0, 20, 10, Decimal("64000.00"), Decimal("9762.71"), "INR", "pending", Decimal("0"), "PO-2045"),
        ("INV-1004", 1, 80, -50, Decimal("4200.00"), Decimal("336.00"), "USD", "overdue", Decimal("0"), "PO-2002"),
        ("INV-1005", 2, 18, 12, Decimal("125000.00"), Decimal("19067.80"), "INR", "pending", Decimal("0"), "PO-2003"),
        ("INV-1006", 3, 55, -25, Decimal("7850.00"), Decimal("628.00"), "USD", "partially_paid", Decimal("0.50"), "PO-2004"),
    ]

    for idx, (inv_num, v_idx, inv_ago, due_offset, total, tax, curr, inv_status, paid_ratio, po_num) in enumerate(canonical_specs, start=1):
        vendor = vendors[v_idx]
        inv_dt = today - timedelta(days=inv_ago)
        due_dt = today + timedelta(days=due_offset)
        subtotal = (total - tax).quantize(Decimal("0.01"))
        inv = Invoice(
            id=f"inv-{idx:04d}",
            invoice_number=inv_num,
            vendor_id=vendor.id,
            invoice_date=inv_dt,
            due_date=due_dt,
            total_amount=total,
            tax_amount=tax,
            currency=curr,
            status=inv_status,
            reconciliation_status="matched" if po_num else "unreconciled",
            po_number=po_num,
            notes=f"Canonical seeded invoice {inv_num}",
        )
        inv.line_items.append(
            InvoiceLineItem(
                description=LINE_ITEM_DESCRIPTIONS[idx % len(LINE_ITEM_DESCRIPTIONS)],
                quantity=Decimal("1.000"),
                unit_price=subtotal,
                tax_rate=(tax / subtotal).quantize(Decimal("0.0001")) if subtotal else Decimal("0.0000"),
                total=total,
            )
        )
        invoices.append(inv)
        if paid_ratio > 0:
            paid_amt = (total * paid_ratio).quantize(Decimal("0.01"))
            payments.append(
                Payment(
                    invoice_id=inv.id,
                    amount=paid_amt,
                    currency=curr,
                    payment_date=inv_dt + timedelta(days=12),
                    transaction_reference=f"TXN-SEED-{pay_counter:04d}",
                    status="completed",
                )
            )
            pay_counter += 1

    # Remaining regular invoices up to INV-1102
    for idx in range(7, 103):
        vendor = vendors[(idx - 1) % len(vendors)]
        curr = vendor_currencies[vendor.id]
        inv_num = f"INV-{1000 + idx}"
        bucket = idx % 5
        inv_dt = today - timedelta(days=rng.randint(10, 120))
        if bucket == 0:
            # Paid
            due_dt = inv_dt + timedelta(days=30)
            status = "paid"
        elif bucket == 1:
            # Overdue > 30 days
            due_dt = today - timedelta(days=rng.randint(31, 75))
            status = "overdue"
        elif bucket == 2:
            # Overdue < 30 days
            due_dt = today - timedelta(days=rng.randint(3, 25))
            status = "overdue"
        elif bucket == 3:
            # Partially paid
            due_dt = today - timedelta(days=rng.randint(-10, 20))
            status = "partially_paid"
        else:
            # Pending
            due_dt = today + timedelta(days=rng.randint(5, 30))
            status = "pending"

        po = pos[(idx - 1) % 45] if idx % 3 != 0 else None
        if po and po.vendor_id == vendor.id:
            po_num = po.po_number
            subtotal = po.total_amount
            curr = po.currency
        else:
            po_num = None
            base_val = rng.choice([24000, 48000, 75000, 112000, 185000]) if curr == "INR" else rng.choice([650, 1400, 2900, 5400, 9200])
            subtotal = Decimal(str(base_val))

        tax_rate = Decimal("0.1800") if curr == "INR" else Decimal("0.0800")
        tax = (subtotal * tax_rate).quantize(Decimal("0.01"))
        total = (subtotal + tax).quantize(Decimal("0.01"))

        inv = Invoice(
            id=f"inv-{idx:04d}",
            invoice_number=inv_num,
            vendor_id=vendor.id,
            invoice_date=inv_dt,
            due_date=due_dt,
            total_amount=total,
            tax_amount=tax,
            currency=curr,
            status=status,
            reconciliation_status="matched" if (po_num and status == "paid") else "unreconciled",
            po_number=po_num,
        )
        inv.line_items.append(
            InvoiceLineItem(
                description=LINE_ITEM_DESCRIPTIONS[idx % len(LINE_ITEM_DESCRIPTIONS)],
                quantity=Decimal("2.000"),
                unit_price=(subtotal / Decimal("2")).quantize(Decimal("0.01")),
                tax_rate=tax_rate,
                total=total,
            )
        )
        invoices.append(inv)

        if status == "paid":
            payments.append(
                Payment(
                    invoice_id=inv.id,
                    amount=total,
                    currency=curr,
                    payment_date=min(today, inv_dt + timedelta(days=15)),
                    transaction_reference=f"TXN-SEED-{pay_counter:04d}",
                    status="completed",
                )
            )
            pay_counter += 1
        elif status == "partially_paid":
            part = (total * Decimal("0.45")).quantize(Decimal("0.01"))
            payments.append(
                Payment(
                    invoice_id=inv.id,
                    amount=part,
                    currency=curr,
                    payment_date=min(today, inv_dt + timedelta(days=18)),
                    transaction_reference=f"TXN-SEED-{pay_counter:04d}",
                    status="completed",
                )
            )
            pay_counter += 1

    # 5. Exact duplicate, near-duplicate, and deliberately inconsistent invoices (INV-1103..INV-1108)
    special_invoices = [
        # Exact duplicate of INV-1001
        Invoice(
            id="inv-0103",
            invoice_number="INV-1001",
            vendor_id="vendor-001",
            invoice_date=today - timedelta(days=73),
            due_date=today - timedelta(days=43),
            total_amount=Decimal("145000.00"),
            tax_amount=Decimal("22118.64"),
            currency="INR",
            status="pending",
            reconciliation_status="flagged_duplicate",
            po_number="PO-2001",
            notes="Exact duplicate submission of INV-1001",
        ),
        # Near-duplicate of INV-1005 (slightly different invoice number, same vendor/amount/date)
        Invoice(
            id="inv-0104",
            invoice_number="INV-1005-A",
            vendor_id="vendor-003",
            invoice_date=today - timedelta(days=17),
            due_date=today + timedelta(days=13),
            total_amount=Decimal("125000.00"),
            tax_amount=Decimal("19067.80"),
            currency="INR",
            status="pending",
            reconciliation_status="unreconciled",
            po_number="PO-2003",
            notes="Near-duplicate invoice submitted by Bharat Logistics",
        ),
        # Exact duplicate of INV-1004
        Invoice(
            id="inv-0105",
            invoice_number="INV-1004",
            vendor_id="vendor-002",
            invoice_date=today - timedelta(days=79),
            due_date=today - timedelta(days=49),
            total_amount=Decimal("4200.00"),
            tax_amount=Decimal("336.00"),
            currency="USD",
            status="pending",
            reconciliation_status="flagged_duplicate",
            po_number="PO-2002",
            notes="Exact duplicate USD invoice from Apex Cloud",
        ),
        # Deliberately inconsistent invoice: line item total does NOT match header total_amount
        Invoice(
            id="inv-0106",
            invoice_number="INV-1106",
            vendor_id="vendor-005",
            invoice_date=today - timedelta(days=14),
            due_date=today + timedelta(days=16),
            total_amount=Decimal("99500.00"),
            tax_amount=Decimal("15000.00"),
            currency="INR",
            status="pending",
            reconciliation_status="mismatch",
            po_number="PO-2005",
            notes="Deliberately inconsistent header vs line item and PO amount",
        ),
        # Missing GRN invoice referencing PO-2050 (which has no GoodsReceipt)
        Invoice(
            id="inv-0107",
            invoice_number="INV-1107",
            vendor_id="vendor-006",
            invoice_date=today - timedelta(days=10),
            due_date=today + timedelta(days=20),
            total_amount=po_by_number["PO-2050"].total_amount,
            tax_amount=Decimal("0.00"),
            currency=po_by_number["PO-2050"].currency,
            status="pending",
            reconciliation_status="missing_grn",
            po_number="PO-2050",
            notes="PO-2050 missing goods receipt",
        ),
        # Partial GRN quantity mismatch invoice referencing PO-2048
        Invoice(
            id="inv-0108",
            invoice_number="INV-1108",
            vendor_id="vendor-004",
            invoice_date=today - timedelta(days=11),
            due_date=today + timedelta(days=19),
            total_amount=po_by_number["PO-2048"].total_amount,
            tax_amount=Decimal("0.00"),
            currency=po_by_number["PO-2048"].currency,
            status="pending",
            reconciliation_status="quantity_mismatch",
            po_number="PO-2048",
            notes="Invoice bills full PO-2048 quantity while GRN shows partial delivery",
        ),
    ]
    for s_inv in special_invoices:
        line_amt = s_inv.total_amount if s_inv.invoice_number != "INV-1106" else Decimal("75000.00")
        s_inv.line_items.append(
            InvoiceLineItem(
                description="Enterprise Cloud Compute Subscription" if s_inv.invoice_number in ("INV-1001", "INV-1004") else "Precision Components Batch",
                quantity=Decimal("1.000"),
                unit_price=line_amt,
                tax_rate=Decimal("0.0000"),
                total=line_amt,
            )
        )
    invoices.extend(special_invoices)

    db.add_all(invoices)
    db.flush()
    db.add_all(payments)

    # 6. Initial Prompt Versions for Evaluation & Prompt Engineering
    prompts = [
        PromptVersion(
            agent_name="supervisor",
            version="v1.0",
            system_prompt=(
                "You are the FinVoice Supervisor Agent. Classify the financial intent, route subtasks to "
                "specialized agents (research, finance, compliance, communication, invoice_intel), enforce "
                "human approval before any write action, and consolidate verified grounded outputs."
            ),
            description="Initial production supervisor prompt with strict grounding and HITL routing",
            is_active=True,
        ),
        PromptVersion(
            agent_name="supervisor",
            version="v1.1-concise",
            system_prompt=(
                "You are FinVoice Supervisor. Decompose financial requests into minimal parallel tool-backed "
                "steps, verify monetary totals solely from Finance Agent Decimal results, cite RAG sources, "
                "and trigger human approval cards for emails, payments, or status mutations."
            ),
            description="Concise structured planner prompt variant for A/B latency and accuracy testing",
            is_active=False,
        ),
    ]
    db.add_all(prompts)
    db.commit()

    return {
        "seeded": 1,
        "users": len(users),
        "vendors": len(vendors),
        "purchase_orders": len(pos),
        "invoices": len(invoices),
        "payments": len(payments),
    }


if __name__ == "__main__":
    from app.database.session import SessionLocal
    from app.database.base import Base
    from app.database.session import engine

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        summary = seed_database(session)
        print("Seed summary:", summary)
