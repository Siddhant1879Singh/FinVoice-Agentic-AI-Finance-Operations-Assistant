"""Supervisor Agent: intent classification, entity extraction, planning, and grounded consolidation."""

import json
import re
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.llm_provider import get_llm_service
from app.agents.observability import make_timeline_event, track_agent_execution
from app.agents.prompts.registry import detect_prompt_injection, get_prompt
from app.agents.state import FinVoiceState

KNOWN_VENDORS = [
    "Acme Technologies",
    "Acme",
    "Apex Cloud",
    "Bharat Logistics",
    "Vertex Security",
    "Kaveri Precision",
    "NorthStar Data",
    "Surya Renewable",
    "Helios Semiconductor",
    "Indus Enterprise",
    "Meridian Global",
    "Deccan Office",
    "Cascade Network",
    "Triveni Packaging",
    "Cobalt AI",
    "Malabar Freight",
    "Quantum Legal",
    "Vanguard Facility",
    "Stratos Telecom",
    "Narmada Industrial",
    "Horizon Cloud",
    "Ganga Print",
    "Silverline Payroll",
]


class IntentPlanSchema(BaseModel):
    intent: str = Field(description="Classified financial intent")
    vendor_name: str | None = None
    invoice_number: str | None = None
    po_number: str | None = None
    currency: str | None = None
    min_days_overdue: int | None = None


def _deterministic_classify(user_request: str, has_uploaded_doc: bool = False) -> IntentPlanSchema:
    text = user_request.strip()
    lower = text.lower()

    inv_match = re.search(r"\b(INV-\d+(?:-[A-Z0-9]+)?)\b", text, re.IGNORECASE)
    po_match = re.search(r"\b(PO-\d+)\b", text, re.IGNORECASE)
    days_match = re.search(r"(\d+)\s+days?", lower)

    vendor_name = None
    for v in KNOWN_VENDORS:
        if v.lower() in lower:
            vendor_name = v
            break

    currency = "USD" if ("usd" in lower or "$" in text) else ("INR" if ("inr" in lower or "₹" in text or "lakh" in lower) else None)
    min_days = int(days_match.group(1)) if days_match else (30 if "overdue" in lower and "30" in lower else None)

    if any(w in lower for w in ("weather", "recipe", "football", "movie", "joke", "cricket score")):
        intent = "unsupported_query"
    elif any(w in lower for w in ("bank transaction", "reconciliation run", "reconciliation proposal", "superseded", "competing candidate", "unresolved transaction", "amount mismatch", "reconciliation exception")):
        intent = "multi_source_reconciliation_query"
    elif has_uploaded_doc or any(w in lower for w in ("reconcile", "match", "purchase order", "goods receipt", "3-way", "three-way")):
        intent = "three_way_reconciliation"
    elif any(w in lower for w in ("approve payment", "pay invoice", "execute payment", "release payment", "make payment")):
        intent = "payment_approval"
    elif any(w in lower for w in ("reminder", "email", "follow up", "follow-up", "notify vendor", "send mail")):
        intent = "vendor_reminder"
    elif any(w in lower for w in ("duplicate", "duplicates", "double billing")):
        intent = "duplicate_detection"
    elif any(w in lower for w in ("policy", "approval limit", "lakh", "threshold", "guidelines", "contract term", "reimbursement", "procurement rule")):
        intent = "policy_query"
    elif any(w in lower for w in ("overdue", "past due", "late invoice")):
        intent = "overdue_invoices"
    elif any(w in lower for w in ("summary", "overview", "this month", "spending", "trend", "total payables")):
        intent = "financial_summary"
    elif any(w in lower for w in ("outstanding", "balance", "owe", "exposure")):
        intent = "outstanding_balance"
    elif inv_match:
        intent = "invoice_lookup"
    elif vendor_name or "vendor" in lower:
        intent = "vendor_lookup"
    elif len(lower.split()) <= 2:
        intent = "clarification_needed"
    else:
        intent = "general_query"

    return IntentPlanSchema(
        intent=intent,
        vendor_name=vendor_name,
        invoice_number=inv_match.group(1).upper() if inv_match else None,
        po_number=po_match.group(1).upper() if po_match else None,
        currency=currency,
        min_days_overdue=min_days,
    )


def _plan_for_intent(intent: str) -> tuple[list[str], list[str]]:
    if intent == "overdue_invoices":
        return (
            ["Query overdue invoices", "Calculate days overdue & balances", "Consolidate grounded report"],
            ["research", "finance"],
        )
    if intent == "vendor_reminder":
        return (
            ["Retrieve vendor & invoices", "Calculate overdue balances", "Draft reminder & request human approval"],
            ["research", "finance", "communication"],
        )
    if intent == "three_way_reconciliation":
        return (
            ["Retrieve invoice, PO & goods receipts", "Run deterministic 3-way reconciliation & duplicate check"],
            ["research", "invoice"],
        )
    if intent == "multi_source_reconciliation_query":
        return (
            ["Query multi-source reconciliation runs, canonical transactions, exceptions & superseded proposals"],
            ["finance"],
        )
    if intent == "payment_approval":
        return (
            ["Retrieve invoice & payment history", "Calculate outstanding balance", "Verify RBAC & approval policy", "Request explicit human approval"],
            ["research", "finance", "compliance"],
        )
    if intent == "policy_query":
        return (
            ["Search finance policy documents (RAG)", "Return grounded rule with source citations"],
            ["research"],
        )
    if intent in {"financial_summary", "outstanding_balance", "duplicate_detection"}:
        return (
            ["Retrieve financial records", "Execute deterministic Decimal calculations", "Consolidate summary"],
            ["research", "finance"],
        )
    if intent in {"invoice_lookup", "vendor_lookup", "general_query"}:
        return (
            ["Retrieve requested financial records", "Verify balances"],
            ["research", "finance"],
        )
    return ([], [])


def run_supervisor_plan(state: FinVoiceState, db: Session) -> dict[str, Any]:
    req = state.get("user_request", "")
    conv_id = state.get("conversation_id")

    with track_agent_execution(
        db,
        conversation_id=conv_id,
        agent_name="supervisor",
        task="Classify intent and plan multi-agent workflow",
        input_summary=req,
        retry_count=state.get("retry_count", 0),
    ) as exec_row:
        injected, matched = detect_prompt_injection(req)
        if injected:
            exec_row.status = "blocked"
            exec_row.output_summary = f"Prompt injection detected: {matched}"
            return {
                "detected_intent": "prompt_injection",
                "security_blocked": True,
                "task_status": "blocked",
                "execution_plan": ["Security check blocked adversarial directive"],
                "target_agents": [],
                "errors": [f"Blocked potential prompt injection directive: '{matched}'"],
                "timeline": [
                    make_timeline_event(
                        "Supervisor Agent",
                        "Security & prompt-injection screening",
                        "blocked",
                        "Request blocked due to unsafe instruction override attempt.",
                    )
                ],
            }

        det_plan = _deterministic_classify(req, has_uploaded_doc=bool(state.get("uploaded_document_data")))
        llm_service = get_llm_service()
        # Use structured LLM classification only when live provider is configured, merged with regex entities
        if llm_service.active_provider_info()["active_provider"] != "local_fallback":
            llm_res = llm_service.invoke_structured(
                get_prompt("supervisor", state.get("prompt_version", "v1.0")),
                f"Classify intent and extract entities from: {req}",
                IntentPlanSchema,
                fallback_obj=det_plan,
            )
            exec_row.token_usage += llm_res.tokens_used
            parsed = llm_res.parsed or det_plan
            # Preserve exact deterministic entities if LLM omitted them
            if det_plan.invoice_number and not parsed.invoice_number:
                parsed.invoice_number = det_plan.invoice_number
            if det_plan.po_number and not parsed.po_number:
                parsed.po_number = det_plan.po_number
            if det_plan.vendor_name and not parsed.vendor_name:
                parsed.vendor_name = det_plan.vendor_name
        else:
            parsed = det_plan

        steps, targets = _plan_for_intent(parsed.intent)
        entities = {
            k: v
            for k, v in parsed.model_dump().items()
            if k != "intent" and v is not None
        }
        exec_row.output_summary = f"Intent={parsed.intent}; Targets={targets}"

    return {
        "detected_intent": parsed.intent,
        "extracted_entities": entities,
        "execution_plan": steps,
        "target_agents": targets,
        "task_status": "running",
        "security_blocked": False,
        "timeline": [
            make_timeline_event(
                "Supervisor Agent",
                f"Planned workflow for '{parsed.intent}'",
                "completed",
                f"Delegating to: {', '.join(targets) or 'direct response'}",
            )
        ],
    }


def _build_deterministic_summary(state: FinVoiceState) -> str:
    intent = state.get("detected_intent", "general_query")
    if state.get("security_blocked"):
        return (
            "I cannot process this request because it contains instructions attempting to override "
            "FinVoice security, authorization, or policy boundaries."
        )
    if intent == "unsupported_query":
        return (
            "I am FinVoice, your AI Finance Employee. I can only assist with financial operations such as "
            "invoices, vendor balances, overdue tracking, three-way reconciliation, duplicate detection, "
            "payment approvals, and company financial policies."
        )
    if intent == "clarification_needed":
        return (
            "Could you clarify your financial request? For example, you can ask for overdue invoices, "
            "a vendor's outstanding balance, three-way PO reconciliation, or a payment approval by invoice number."
        )

    if state.get("task_status") == "blocked" and state.get("errors"):
        return f"Action blocked by Compliance Policy: {'; '.join(state['errors'])}"

    calcs = state.get("financial_calculations", {})
    retrieved = state.get("retrieved_records", {})
    agent_results = state.get("agent_results", {})
    approval = state.get("approval_request")
    citations = state.get("citations", [])

    lines: list[str] = []

    if "overdue_invoices" in calcs:
        ov = calcs["overdue_invoices"]
        lines.append(f"Found **{ov['count']}** overdue invoice(s).")
        if ov.get("total_outstanding_by_currency"):
            totals = ", ".join(f"{cur} {amt}" for cur, amt in ov["total_outstanding_by_currency"].items())
            lines.append(f"Total overdue outstanding: **{totals}**.")
        for inv in ov.get("invoices", [])[:8]:
            lines.append(
                f"- **{inv['invoice_number']}** ({inv['vendor_name']}): Due {inv['due_date']} "
                f"({inv['days_overdue']} days overdue) — Total {inv['currency']} {inv['total_amount']}, "
                f"Paid {inv['currency']} {inv['paid_amount']}, Outstanding **{inv['currency']} {inv['outstanding_amount']}**."
            )

    if "outstanding_balance" in calcs and "overdue_invoices" not in calcs:
        bal = calcs["outstanding_balance"]
        lines.append(f"Outstanding balance summary for **{bal['scope']}** ({bal['invoice_count']} invoice(s)):")
        for cur, amt in bal.get("outstanding_by_currency", {}).items():
            invoiced = bal.get("total_invoiced_by_currency", {}).get(cur, "0.00")
            paid = bal.get("total_paid_by_currency", {}).get(cur, "0.00")
            overdue = bal.get("overdue_by_currency", {}).get(cur, "0.00")
            lines.append(
                f"- **{cur}**: Invoiced {invoiced} | Paid {paid} | Outstanding **{amt}** (Overdue: {overdue})"
            )

    if "financial_summary" in calcs:
        fs = calcs["financial_summary"]
        lines.append(f"Financial Summary (**{fs['period_label']}**, {fs['total_invoices']} invoices):")
        for cur, out_amt in fs.get("total_outstanding_by_currency", {}).items():
            ov_amt = fs.get("total_overdue_by_currency", {}).get(cur, "0.00")
            lines.append(f"- **{cur}** Outstanding: **{out_amt}** (Overdue exposure: {ov_amt})")
        if fs.get("top_vendors_by_outstanding"):
            lines.append("Top vendors by outstanding balance:")
            for v in fs["top_vendors_by_outstanding"][:5]:
                lines.append(f"- {v['vendor_name']}: {v['currency']} {v['outstanding_amount']}")

    if "duplicate_invoices" in calcs:
        dups = calcs["duplicate_invoices"]
        lines.append(
            f"Duplicate Scan Results: **{dups['confirmed_count']}** confirmed duplicate(s) and "
            f"**{dups['potential_count']}** potential duplicate(s)."
        )
        for d in dups.get("duplicates", [])[:6]:
            lines.append(
                f"- [{d['classification']}] {d['primary_invoice']} vs {d['duplicate_invoice']} "
                f"({d['vendor_name']}, {d['currency']} {d['amount']}, confidence {d['confidence']:.0%})"
            )

    if "reconciliation" in calcs:
        rec = calcs["reconciliation"]
        lines.append(
            f"Three-Way Reconciliation for **{rec['invoice_number']}** (PO: {rec.get('po_number') or 'None'}): "
            f"Status = **{rec['match_status']}** | Approved for payment: **{rec['approved_for_payment']}**."
        )
        lines.append(rec["summary"])
        for disc in rec.get("discrepancies", []):
            lines.append(f"- [{disc.get('severity', 'info').upper()}] {disc.get('message')}")

    if "multi_source_reconciliation" in calcs:
        msr = calcs["multi_source_reconciliation"]
        run_info = msr.get("run")
        if run_info:
            lines.append(
                f"Latest Reconciliation Run (**{run_info['name']}**, mode={run_info['source_mode']}): "
                f"**{run_info['total_records']}** source records | Exact: {run_info['exact_matches']}, "
                f"Fuzzy: {run_info['fuzzy_matches']}, AI: {run_info['ai_matches']}, "
                f"Exceptions: {run_info['exceptions_count']}, Superseded: {run_info['superseded_count']}."
            )
            lines.append(
                f"Canonical Value: **{run_info['total_canonical_value']}** "
                f"(Matched: {run_info['matched_canonical_value']}, Unresolved: {run_info['unresolved_canonical_value']})."
            )
        else:
            lines.append("No multi-source reconciliation runs have been executed yet.")
        if msr.get("unresolved_transactions"):
            lines.append(f"Unresolved canonical transactions ({len(msr['unresolved_transactions'])}):")
            for tx in msr["unresolved_transactions"][:6]:
                lines.append(
                    f"- **{tx['canonical_key']}** ({tx['counterparty']}): {tx['currency']} {tx['canonical_amount']} "
                    f"on {tx['transaction_date']} ({tx.get('exception_reason') or tx['reconciliation_status']})"
                )
        if msr.get("exceptions"):
            lines.append(f"Reconciliation exceptions ({len(msr['exceptions'])}):")
            for ex in msr["exceptions"][:6]:
                lines.append(
                    f"- [{ex['reason_code']}] **{ex['record_key']}** ({ex['counterparty']}, {ex['currency']} {ex['amount']}): {ex['explanation']}"
                )
        if msr.get("superseded"):
            lines.append(f"Competing / Superseded proposals ({len(msr['superseded'])}):")
            for sp in msr["superseded"][:5]:
                lines.append(
                    f"- **{sp['record_key']}** superseded by `{sp.get('winning_candidate')}`: {sp['rationale']}"
                )

    if "policy_passages" in retrieved:
        passages = retrieved["policy_passages"]
        if not passages:
            lines.append(
                "I could not find any supporting company financial policy document in the knowledge base for this question. "
                "Please upload the relevant policy PDF so I can answer with verified citations."
            )
        else:
            lines.append("Based on the retrieved financial policy documents:")
            for p in passages[:3]:
                lines.append(
                    f"- **{p['document_title']}** (v{p['version']}, section: {p.get('section_title') or 'General'}, "
                    f"score {p['score']:.2f}): {p['content'][:400]}"
                )

    if "invoice_detail" in retrieved and not lines:
        inv = retrieved["invoice_detail"]["invoice"]
        lines.append(
            f"Invoice **{inv['invoice_number']}** ({inv['vendor_name']}): Status **{inv['status']}**, "
            f"Total {inv['currency']} {inv['total_amount']}, Paid {inv['currency']} {inv['paid_amount']}, "
            f"Outstanding **{inv['currency']} {inv['outstanding_amount']}**, Due {inv['due_date']}."
        )

    if approval:
        op = approval["operation_type"]
        if op == "send_email":
            lines.append(
                f"\n**Human Approval Required (ID: `{approval['approval_id']}`)** to send email to "
                f"`{approval['recipient_email']}` with subject: *{approval['subject']}*."
            )
        elif op == "execute_payment":
            lines.append(
                f"\n**Human Approval Required (ID: `{approval['approval_id']}`)** to execute simulated payment "
                f"for **{approval['invoice_number']}** ({approval['currency']} {approval['amount']}). "
                "Note: This uses the simulated payment provider and is not a real bank wire."
            )

    comp = agent_results.get("compliance_agent", {})
    if comp and not comp.get("checks_passed", True) and comp.get("reason"):
        lines.append(f"\nCompliance Check Failed: {comp['reason']}")

    if not lines and retrieved.get("invoices"):
        invs = retrieved["invoices"].get("invoices", [])
        lines.append(f"Found {len(invs)} matching invoice(s):")
        for inv in invs[:6]:
            lines.append(
                f"- **{inv['invoice_number']}** ({inv['vendor_name']}): {inv['currency']} {inv['outstanding_amount']} outstanding ({inv['status']})"
            )

    if citations and not any("policy" in l.lower() for l in lines[:1]):
        unique_titles = list(dict.fromkeys(c["title"] for c in citations))[:5]
        lines.append(f"\nSources: {', '.join(unique_titles)}")

    return "\n".join(lines) if lines else "No matching financial records were found for your request."


def run_supervisor_consolidate(state: FinVoiceState, db: Session) -> dict[str, Any]:
    conv_id = state.get("conversation_id")
    grounded_text = _build_deterministic_summary(state)

    with track_agent_execution(
        db,
        conversation_id=conv_id,
        agent_name="supervisor",
        task="Consolidate final grounded financial response",
        input_summary=state.get("user_request", ""),
        retry_count=state.get("retry_count", 0),
    ) as exec_row:
        llm_service = get_llm_service()
        info = llm_service.active_provider_info()
        model_used = info["active_model"]
        tokens_used = 0

        if info["active_provider"] != "local_fallback" and not state.get("security_blocked"):
            sys_prompt = (
                get_prompt("supervisor", state.get("prompt_version", "v1.0"))
                + " Preserve every number, currency, invoice ID, and citation verbatim from the verified draft."
            )
            user_prompt = (
                f"User Request: {state.get('user_request')}\n\n"
                f"Verified Grounded Facts:\n{grounded_text}"
            )
            llm_res = llm_service.invoke_text(sys_prompt, user_prompt, fallback_text=grounded_text)
            final_text = llm_res.content
            tokens_used = llm_res.tokens_used
            model_used = llm_res.model_name
            exec_row.token_usage = tokens_used
        else:
            final_text = grounded_text

        exec_row.output_summary = final_text[:300]

    final_status = state.get("task_status")
    if final_status not in {"awaiting_approval", "blocked"}:
        final_status = "completed"

    return {
        "final_response": final_text,
        "task_status": final_status,
        "model_used": model_used,
        "total_tokens": (state.get("total_tokens", 0) or 0) + tokens_used,
        "timeline": [
            make_timeline_event(
                "Supervisor Agent",
                "Finalizing grounded response",
                final_status,
                f"Completed via {model_used}",
            )
        ],
    }
