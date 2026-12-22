"""Reproducible seed-based synthetic multi-source dataset generator for reconciliation benchmarks."""

from __future__ import annotations

from dataclasses import dataclass, field
import datetime as dt
from decimal import Decimal
import random
from typing import Any

from app.reconciliation.schemas import GroundTruthStore, GroundTruthTransaction

SYNTHETIC_COUNTERPARTIES = [
    {"canonical": "Amazon Web Services Inc", "category": "Cloud Infrastructure", "variations": ["AWS Cloud Services", "AMZN WEB SERVICES", "AWS*US-EAST-1"], "range": (1000, 9000), "currency": "USD"},
    {"canonical": "Google Cloud", "category": "Cloud Infrastructure", "variations": ["GCP Cloud", "GOOGLE*CLOUD", "Google Cloud Platform"], "range": (500, 5000), "currency": "USD"},
    {"canonical": "Microsoft Azure", "category": "Cloud Infrastructure", "variations": ["MSFT AZURE", "Azure Cloud Services", "MS AZURE COMPUTING"], "range": (800, 6000), "currency": "USD"},
    {"canonical": "Stripe", "category": "Payment Processing", "variations": ["Stripe Inc", "STRIPE*PAYMENTS", "Stripe Checkout"], "range": (100, 2000), "currency": "USD"},
    {"canonical": "Salesforce", "category": "Software", "variations": ["Salesforce.com", "SALESFORCE CRM", "SFDC"], "range": (2000, 8000), "currency": "USD"},
    {"canonical": "Slack", "category": "Software", "variations": ["Slack Technologies", "SLACK*WORK", "SLACKHQ"], "range": (200, 1500), "currency": "USD"},
    {"canonical": "Datadog", "category": "Software", "variations": ["Datadog Inc", "DATADOG*MONITOR", "Datadog Monitoring"], "range": (1000, 4000), "currency": "USD"},
    {"canonical": "Snowflake", "category": "Software", "variations": ["Snowflake Computing", "SNOWFLAKE*DB", "Snowflake Inc"], "range": (1500, 7000), "currency": "USD"},
    {"canonical": "Acme Technologies", "category": "IT Services", "variations": ["Acme Tech", "ACME TECHNOLOGIES PVT LTD"], "range": (1200, 6500), "currency": "USD"},
    {"canonical": "Vertex Security", "category": "Security", "variations": ["Vertex Security Corp", "VERTEX*SEC"], "range": (900, 4500), "currency": "USD"},
]


@dataclass
class SyntheticDataset:
    ledger_records: list[dict[str, Any]] = field(default_factory=list)
    bank_records: list[dict[str, Any]] = field(default_factory=list)
    invoice_records: list[dict[str, Any]] = field(default_factory=list)
    ground_truth_store: GroundTruthStore = field(default_factory=GroundTruthStore)


class SyntheticDataGenerator:
    """Generates reproducible multi-source ledger, bank, and invoice datasets with ground truth."""

    def __init__(self, seed: int = 42):
        self.rng = random.Random(seed)

    def generate(self, num_transactions: int = 40) -> SyntheticDataset:
        ds = SyntheticDataset()

        for i in range(num_transactions):
            vendor = self.rng.choice(SYNTHETIC_COUNTERPARTIES)
            canonical = vendor["canonical"]
            lo, hi = vendor["range"]
            base_amount = Decimal(str(round(self.rng.uniform(lo, hi), 2))).quantize(Decimal("0.01"))
            base_currency = vendor["currency"]
            base_date = dt.date(2025, 1, 1) + dt.timedelta(days=self.rng.randint(0, 300))

            gt_id = f"GT-{i + 1:04d}"
            ledger_id = f"L-{i + 1:04d}"
            bank_id = f"B-{i + 1:04d}"
            invoice_id = f"I-{i + 1:04d}"
            ref_id = f"REF-{gt_id}"

            bucket = i % 10
            bank_date = base_date
            bank_amount = base_amount
            bank_name = canonical
            skip_bank = False
            skip_invoice = False

            if bucket in (0, 1, 2):
                # Exact match
                pass
            elif bucket in (3, 4):
                # Timing lag
                bank_date = base_date + dt.timedelta(days=self.rng.randint(1, 4))
                bank_name = self.rng.choice([canonical, canonical.upper()])
            elif bucket in (5, 6):
                # Minor wire fee variance
                fee = Decimal(str(round(self.rng.uniform(5.0, 22.0), 2)))
                bank_amount = (base_amount - fee).quantize(Decimal("0.01"))
            elif bucket in (7, 8):
                # Name noise / alias variation
                bank_name = self.rng.choice(vendor["variations"])
            else:
                # Missing record (~10%)
                if self.rng.random() < 0.5:
                    skip_bank = True
                else:
                    skip_invoice = True

            inv_date = base_date - dt.timedelta(days=self.rng.randint(0, 2))
            inv_name = canonical if bucket != 8 else self.rng.choice(vendor["variations"])

            source_ids: dict[str, list[str]] = {"LEDGER": [ledger_id]}
            ds.ledger_records.append({
                "ledger_id": ledger_id,
                "posting_date": base_date.isoformat(),
                "amount": str(base_amount),
                "currency": base_currency,
                "vendor_account": canonical,
                "reference": ref_id,
                "entry_type": "DEBIT",
            })

            if not skip_bank:
                source_ids["BANK"] = [bank_id]
                ds.bank_records.append({
                    "transaction_id": bank_id,
                    "value_date": bank_date.strftime("%m/%d/%Y"),
                    "settled_amount": str(bank_amount),
                    "currency_code": base_currency,
                    "statement_narrative": bank_name,
                    "ref_code": ref_id,
                    "direction": "OUT",
                })

            if not skip_invoice:
                source_ids["INVOICE"] = [invoice_id]
                ds.invoice_records.append({
                    "internal_invoice_id": invoice_id,
                    "invoice_date": inv_date.isoformat(),
                    "total_amount": str(base_amount),
                    "billing_currency": base_currency,
                    "supplier_name": inv_name,
                    "invoice_number": ref_id,
                })

            ds.ground_truth_store.add_transaction(
                GroundTruthTransaction(
                    gt_id=gt_id,
                    date=base_date,
                    base_amount=base_amount,
                    base_currency=base_currency,
                    canonical_counterparty=canonical,
                    category=vendor["category"],
                    description=f"Synthetic transaction #{i + 1}",
                    source_record_ids=source_ids,
                )
            )

        # Inject ~5% intra-source duplicate bank clones
        dup_count = max(1, num_transactions // 20)
        for idx in range(min(dup_count, len(ds.bank_records))):
            orig = dict(ds.bank_records[idx])
            orig["transaction_id"] = f"{orig['transaction_id']}-DUP"
            ds.bank_records.append(orig)

        return ds
