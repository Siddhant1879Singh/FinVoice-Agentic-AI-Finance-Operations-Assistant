"""Record normalization, canonical vendor/entity resolution, and currency/date/Decimal parsing."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from app.reconciliation.config import NormalizationConfig, get_reconciliation_config
from app.reconciliation.schemas import NormalizedRecord, SourceType, TransactionDirection

LEGAL_SUFFIXES = {
    "INC", "INCORPORATED", "CORP", "CORPORATION", "LLC", "LTD",
    "LIMITED", "PLC", "PTY", "LLP", "CO", "COMPANY", "GMBH", "SE",
    "PVT", "PRIVATE", "INFRA", "SYSTEMS", "SOLUTIONS",
}

CURRENCY_ALIASES = {
    "$": "USD",
    "US$": "USD",
    "USD": "USD",
    "₹": "INR",
    "RS": "INR",
    "RS.": "INR",
    "INR": "INR",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
}

# Controlled canonical catalog combining enterprise cloud/SaaS vendors and FinVoice vendors
CANONICAL_ENTITY_CATALOG: dict[str, list[str]] = {
    "AMAZON WEB SERVICES INC": [
        "AWS", "AMAZON", "AMAZON WEB SERVICES", "AWS CLOUD SERVICES",
        "AMZN WEB SERVICES", "AWS US-EAST-1", "AWS WEB SERVICES",
    ],
    "GOOGLE CLOUD": [
        "GCP", "GOOGLE", "GOOGLE CLOUD PLATFORM", "GCP CLOUD", "GOOGLE CLOUD",
    ],
    "MICROSOFT AZURE": [
        "MSFT", "AZURE", "MICROSOFT", "MSFT AZURE", "AZURE CLOUD SERVICES",
        "MS AZURE COMPUTING", "MICROSOFT AZURE",
    ],
    "STRIPE": ["STRIPE", "STRIPE INC", "STRIPE PAYMENTS", "STRIPE CHECKOUT"],
    "SALESFORCE": ["SALESFORCE", "SALESFORCE COM", "SALESFORCE CRM", "SFDC", "SALESFORCE INC"],
    "SLACK": ["SLACK", "SLACK TECHNOLOGIES", "SLACK WORK", "SLACK TECH", "SLACKHQ"],
    "ATLASSIAN": ["ATLASSIAN", "JIRA", "CONFLUENCE", "ATLASSIAN JIRA", "ATLASSIAN PTY", "JIRA CONFLUENCE"],
    "DATADOG": ["DATADOG", "DATADOG INC", "DATADOG MONITOR", "DATADOG MONITORING"],
    "SNOWFLAKE": ["SNOWFLAKE", "SNOWFLAKE COMPUTING", "SNOWFLAKE INC", "SNOWFLAKE DB"],
    "GUSTO PAYROLL": ["GUSTO", "GUSTO PAYROLL", "GUSTO INC", "GUSTO HR"],
    "DEEL": ["DEEL", "DEEL INC", "DEEL CONTRACTOR", "DEEL GLOBAL", "DEEL HR"],
    "LATHAM & WATKINS": ["LATHAM", "LATHAM & WATKINS", "LATHAM WATKINS", "LATHAM WATKINS LLP", "L&W LEGAL", "LATHAM AND WATKINS"],
    "KPMG": ["KPMG", "KPMG LLP", "KPMG AUDIT", "KPMG ADVISORY"],
    "WEWORK": ["WEWORK", "WEWORK COMPANIES", "WEWORK OFFICE", "WEWORK RENT"],
    "APPLE ENTERPRISE": ["APPLE", "APPLE INC", "APPLE ENTERPRISE", "APPLE B2B", "APPLE STORE BIZ", "APPLE COMP"],
    "SAP": ["SAP", "SAP SE", "SAP ERP", "SAP GLOBAL", "SAP SOFTWARE"],
    "BRITISH TELECOM": ["BT", "BRITISH TELECOM", "BT GROUP", "BT COMMUNICATIONS", "BRITISH TELECOM PLC"],
    "FEDEX": ["FEDEX", "FEDERAL EXPRESS", "FEDEX SHIPPING", "FEDEX CORP", "FEDEX INC"],
    "SILICON VALLEY BANK": ["SVB", "SILICON VALLEY BANK", "SVB FEES", "SILICON VALLEY BANK INC"],
    "ACME GLOBAL SOLUTIONS": ["ACME", "ACME GLOBAL", "ACME GLOBAL SOLUTIONS", "ACME SOLUTIONS", "ACME CONSULTING", "ACME GLOBAL INC"],
    # FinVoice catalog vendors
    "ACME TECHNOLOGIES": ["ACME TECHNOLOGIES", "ACME TECHNOLOGIES PVT LTD", "ACME TECH"],
    "APEX CLOUD SYSTEMS": ["APEX CLOUD", "APEX CLOUD SYSTEMS"],
    "BHARAT LOGISTICS": ["BHARAT LOGISTICS", "BHARAT LOGISTICS SOLUTIONS"],
    "VERTEX SECURITY": ["VERTEX SECURITY", "VERTEX SECURITY CORP"],
    "KAVERI PRECISION": ["KAVERI PRECISION", "KAVERI PRECISION MANUFACTURING"],
    "NORTHSTAR DATA": ["NORTHSTAR DATA", "NORTHSTAR DATA ANALYTICS"],
    "SURYA RENEWABLE": ["SURYA RENEWABLE", "SURYA RENEWABLE INFRA"],
    "HELIOS SEMICONDUCTOR": ["HELIOS SEMICONDUCTOR", "HELIOS SEMICONDUCTOR LTD"],
    "INDUS ENTERPRISE": ["INDUS ENTERPRISE", "INDUS ENTERPRISE SOFTWARE"],
    "MERIDIAN GLOBAL": ["MERIDIAN GLOBAL", "MERIDIAN GLOBAL CONSULTING"],
    "DECCAN OFFICE": ["DECCAN OFFICE", "DECCAN OFFICE SUPPLIES"],
    "CASCADE NETWORK": ["CASCADE NETWORK", "CASCADE NETWORK HARDWARE"],
    "TRIVENI PACKAGING": ["TRIVENI PACKAGING", "TRIVENI PACKAGING CO"],
    "COBALT AI": ["COBALT AI", "COBALT AI INFRASTRUCTURE"],
    "MALABAR FREIGHT": ["MALABAR FREIGHT", "MALABAR FREIGHT CARRIERS"],
    "QUANTUM LEGAL": ["QUANTUM LEGAL", "QUANTUM LEGAL ADVISORY"],
    "VANGUARD FACILITY": ["VANGUARD FACILITY", "VANGUARD FACILITY SERVICES"],
    "STRATOS TELECOM": ["STRATOS TELECOM", "STRATOS TELECOM GROUP"],
    "NARMADA INDUSTRIAL": ["NARMADA INDUSTRIAL", "NARMADA INDUSTRIAL CHEMICALS"],
    "HORIZON CLOUD": ["HORIZON CLOUD", "HORIZON CLOUD STORAGE"],
    "GANGA PRINT": ["GANGA PRINT", "GANGA PRINT & MEDIA"],
    "SILVERLINE PAYROLL": ["SILVERLINE PAYROLL", "SILVERLINE PAYROLL SYSTEMS"],
}

_ALIAS_TO_CANONICAL: dict[str, str] = {}
for _canonical, _aliases in CANONICAL_ENTITY_CATALOG.items():
    _ALIAS_TO_CANONICAL[_canonical.upper()] = _canonical
    for _alias in _aliases:
        _ALIAS_TO_CANONICAL[_alias.upper()] = _canonical


class RecordNormalizer:
    """Normalizes multi-source raw records into canonical Decimal-safe NormalizedRecord schemas."""

    def __init__(self, config: NormalizationConfig | None = None):
        self.config = config or get_reconciliation_config().normalization

    def normalize_batch(
        self,
        ledger_raw: list[dict[str, Any]],
        bank_raw: list[dict[str, Any]],
        invoice_raw: list[dict[str, Any]],
    ) -> list[NormalizedRecord]:
        records: list[NormalizedRecord] = []
        for raw in ledger_raw:
            records.append(self.normalize_ledger_record(raw))
        for raw in bank_raw:
            records.append(self.normalize_bank_record(raw))
        for raw in invoice_raw:
            records.append(self.normalize_invoice_record(raw))
        return records

    def normalize_ledger_record(self, raw: dict[str, Any]) -> NormalizedRecord:
        rec_id = str(raw.get("ledger_id") or raw.get("id") or "").strip()
        if not rec_id:
            raise ValueError("Ledger record is missing 'ledger_id'.")
        raw_name = str(raw.get("vendor_account") or raw.get("counterparty") or "")
        norm_name, notes = self.normalize_counterparty_with_notes(raw_name)
        canonical = self.map_canonical_entity(norm_name)
        if canonical:
            notes.append(f"Mapped to canonical entity '{canonical}'")
        direction = self._normalize_direction(raw.get("entry_type") or raw.get("direction") or "DEBIT")
        return NormalizedRecord(
            id=rec_id,
            source=SourceType.LEDGER,
            date=self.normalize_date(raw.get("posting_date") or raw.get("date")),
            amount=self.normalize_amount(raw.get("amount")),
            currency=self.normalize_currency(raw.get("currency", "USD")),
            counterparty=norm_name,
            direction=direction,
            canonical_entity=canonical,
            reference_id=self.normalize_reference(raw.get("reference") or raw.get("reference_id")),
            raw_data=raw,
            normalization_notes=notes,
        )

    def normalize_bank_record(self, raw: dict[str, Any]) -> NormalizedRecord:
        rec_id = str(raw.get("transaction_id") or raw.get("id") or "").strip()
        if not rec_id:
            raise ValueError("Bank record is missing 'transaction_id'.")
        raw_name = str(raw.get("statement_narrative") or raw.get("counterparty") or "")
        norm_name, notes = self.normalize_counterparty_with_notes(raw_name)
        canonical = self.map_canonical_entity(norm_name)
        if canonical:
            notes.append(f"Mapped to canonical entity '{canonical}'")
        direction = self._normalize_direction(raw.get("direction") or "DEBIT")
        return NormalizedRecord(
            id=rec_id,
            source=SourceType.BANK,
            date=self.normalize_date(raw.get("value_date") or raw.get("date")),
            amount=self.normalize_amount(raw.get("settled_amount") or raw.get("amount")),
            currency=self.normalize_currency(raw.get("currency_code") or raw.get("currency") or "USD"),
            counterparty=norm_name,
            direction=direction,
            canonical_entity=canonical,
            reference_id=self.normalize_reference(raw.get("ref_code") or raw.get("reference_id")),
            raw_data=raw,
            normalization_notes=notes,
        )

    def normalize_invoice_record(self, raw: dict[str, Any]) -> NormalizedRecord:
        rec_id = str(raw.get("internal_invoice_id") or raw.get("invoice_id") or raw.get("id") or "").strip()
        if not rec_id:
            raise ValueError("Invoice record is missing 'internal_invoice_id'.")
        raw_name = str(raw.get("supplier_name") or raw.get("vendor_name") or raw.get("counterparty") or "")
        norm_name, notes = self.normalize_counterparty_with_notes(raw_name)
        canonical = self.map_canonical_entity(norm_name)
        if canonical:
            notes.append(f"Mapped to canonical entity '{canonical}'")
        return NormalizedRecord(
            id=rec_id,
            source=SourceType.INVOICE,
            date=self.normalize_date(raw.get("invoice_date") or raw.get("date")),
            amount=self.normalize_amount(raw.get("total_amount") or raw.get("amount")),
            currency=self.normalize_currency(raw.get("billing_currency") or raw.get("currency") or "USD"),
            counterparty=norm_name,
            direction=TransactionDirection.DEBIT,
            canonical_entity=canonical,
            reference_id=self.normalize_reference(raw.get("invoice_number") or raw.get("reference_id")),
            raw_data=raw,
            normalization_notes=notes,
        )

    @staticmethod
    def normalize_date(val: Any) -> dt.date:
        if isinstance(val, dt.datetime):
            return val.date()
        if isinstance(val, dt.date):
            return val
        if val is None:
            raise ValueError("Date value is required.")
        text = str(val).strip()
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return dt.datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"Unrecognized date format: '{text}'")

    @staticmethod
    def normalize_amount(val: Any) -> Decimal:
        if isinstance(val, Decimal):
            return abs(val).quantize(Decimal("0.01"))
        if isinstance(val, (int, float)):
            return abs(Decimal(str(val))).quantize(Decimal("0.01"))
        if val is None:
            raise ValueError("Amount value is required.")
        text = str(val).strip()
        is_neg = text.startswith("(") and text.endswith(")")
        cleaned = re.sub(r"[^\d.\-]", "", text)
        if not cleaned or cleaned in {"-", "."}:
            raise ValueError(f"Invalid amount value: '{val}'")
        try:
            dec = Decimal(cleaned)
            if is_neg:
                dec = -abs(dec)
            return abs(dec).quantize(Decimal("0.01"))
        except InvalidOperation as exc:
            raise ValueError(f"Invalid amount value: '{val}'") from exc

    @staticmethod
    def normalize_currency(val: Any) -> str:
        raw = str(val or "USD").strip().upper()
        return CURRENCY_ALIASES.get(raw, raw[:8] if raw else "USD")

    @staticmethod
    def normalize_reference(val: Any) -> str | None:
        if val is None:
            return None
        cleaned = str(val).strip().upper()
        return cleaned or None

    @staticmethod
    def _normalize_direction(val: Any) -> TransactionDirection:
        raw = str(val or "DEBIT").strip().upper()
        if raw in {"CREDIT", "IN", "CR", "RECEIPT"}:
            return TransactionDirection.CREDIT
        return TransactionDirection.DEBIT

    def normalize_counterparty_with_notes(self, raw_name: str) -> tuple[str, list[str]]:
        notes: list[str] = []
        text = (raw_name or "").strip().upper()
        if not text:
            return "", notes

        if self.config.clean_punctuation:
            text = re.sub(r"[\*_/|,.;:]+", " ", text)
            text = re.sub(r"\s+", " ", text).strip()

        if self.config.strip_corporate_suffixes:
            tokens = text.split()
            stripped = [t for t in tokens if t not in LEGAL_SUFFIXES]
            if stripped and len(stripped) < len(tokens):
                notes.append("Stripped legal/corporate suffix")
                text = " ".join(stripped)

        return text, notes

    def map_canonical_entity(self, normalized_name: str) -> str | None:
        if not normalized_name:
            return None
        upper = normalized_name.upper().strip()
        if upper in _ALIAS_TO_CANONICAL:
            return _ALIAS_TO_CANONICAL[upper]
        for alias, canonical in _ALIAS_TO_CANONICAL.items():
            if len(alias) >= 4 and (alias in upper or upper in alias):
                return canonical
        return None
