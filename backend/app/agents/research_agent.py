"""Research Agent: retrieves invoices, vendors, POs, goods receipts, payment histories, and policy RAG."""

from typing import Any

from sqlalchemy.orm import Session

from app.agents.observability import make_timeline_event, track_agent_execution
from app.agents.prompts.registry import sanitize_untrusted_document_text
from app.agents.state import FinVoiceState
from app.tools import tool_registry


def run_research_agent(state: FinVoiceState, db: Session) -> dict[str, Any]:
    intent = state.get("detected_intent", "general_query")
    entities = state.get("extracted_entities", {})
    req = state.get("user_request", "")
    conv_id = state.get("conversation_id")
    ctx = {
        "user_id": state.get("user_id"),
        "user_role": state.get("user_role", "finance_analyst"),
        "conversation_id": conv_id,
    }

    retrieved: dict[str, Any] = {}
    tool_logs: list[dict[str, Any]] = []
    citations: list[dict[str, Any]] = []

    with track_agent_execution(
        db,
        conversation_id=conv_id,
        agent_name="research_agent",
        task=f"Retrieve financial records for intent '{intent}'",
        input_summary=req,
        retry_count=state.get("retry_count", 0),
    ) as exec_row:
        vendor_name = entities.get("vendor_name")
        invoice_number = entities.get("invoice_number")
        po_number = entities.get("po_number")

        if invoice_number:
            res = tool_registry.execute(
                db,
                "research_agent",
                "get_invoice_details",
                {"invoice_id_or_number": invoice_number},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(res.model_dump())
            if res.success and res.data:
                retrieved["invoice_detail"] = res.data
                citations.append(
                    {"source_type": "invoice", "id": invoice_number, "title": f"Invoice {invoice_number}"}
                )

                pay_res = tool_registry.execute(
                    db,
                    "research_agent",
                    "get_payment_history",
                    {"invoice_number": invoice_number},
                    context=ctx,
                    execution_id=exec_row.id,
                )
                tool_logs.append(pay_res.model_dump())
                if pay_res.success and pay_res.data:
                    retrieved["payment_history"] = pay_res.data

        if vendor_name:
            v_res = tool_registry.execute(
                db,
                "research_agent",
                "get_vendor_details",
                {"vendor_id_or_name": vendor_name},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(v_res.model_dump())
            if v_res.success and v_res.data:
                retrieved["vendor"] = v_res.data["vendor"]
                citations.append(
                    {
                        "source_type": "vendor",
                        "id": v_res.data["vendor"]["id"],
                        "title": v_res.data["vendor"]["name"],
                    }
                )

            inv_res = tool_registry.execute(
                db,
                "research_agent",
                "search_invoices",
                {"vendor_name": vendor_name, "limit": 50},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(inv_res.model_dump())
            if inv_res.success and inv_res.data:
                retrieved["vendor_invoices"] = inv_res.data

            pay_res = tool_registry.execute(
                db,
                "research_agent",
                "get_payment_history",
                {"vendor_name": vendor_name, "limit": 30},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(pay_res.model_dump())
            if pay_res.success and pay_res.data:
                retrieved["vendor_payments"] = pay_res.data

        if po_number:
            po_res = tool_registry.execute(
                db,
                "research_agent",
                "search_purchase_orders",
                {"po_number": po_number},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(po_res.model_dump())
            if po_res.success and po_res.data:
                retrieved["purchase_orders"] = po_res.data

            grn_res = tool_registry.execute(
                db,
                "research_agent",
                "get_goods_receipts",
                {"po_number": po_number},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(grn_res.model_dump())
            if grn_res.success and grn_res.data:
                retrieved["goods_receipts"] = grn_res.data

        if intent == "policy_query" or "policy" in req.lower() or "limit" in req.lower() or "approval" in req.lower():
            pol_res = tool_registry.execute(
                db,
                "research_agent",
                "search_finance_policies",
                {"query": req, "top_k": 4},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(pol_res.model_dump())
            if pol_res.success and pol_res.data:
                passages = pol_res.data.get("passages", [])
                for p in passages:
                    p["sanitized_content"] = sanitize_untrusted_document_text(p["content"])
                    citations.append(
                        {
                            "source_type": "policy_document",
                            "id": p["document_id"],
                            "title": p["document_title"],
                            "section": p.get("section_title"),
                            "score": p["score"],
                            "version": p["version"],
                        }
                    )
                retrieved["policy_passages"] = passages

        if not retrieved and intent in {"invoice_lookup", "vendor_lookup", "general_query"}:
            search_res = tool_registry.execute(
                db,
                "research_agent",
                "search_invoices",
                {"query": entities.get("query") or None, "status": entities.get("status"), "limit": 15},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(search_res.model_dump())
            if search_res.success and search_res.data:
                retrieved["invoices"] = search_res.data

            if "vendor" in req.lower() and not vendor_name:
                v_list = tool_registry.execute(
                    db,
                    "research_agent",
                    "search_vendors",
                    {"limit": 15},
                    context=ctx,
                    execution_id=exec_row.id,
                )
                tool_logs.append(v_list.model_dump())
                if v_list.success and v_list.data:
                    retrieved["vendors"] = v_list.data

        exec_row.output_summary = f"Retrieved keys: {', '.join(retrieved.keys()) or 'none'}"

    return {
        "retrieved_records": retrieved,
        "tool_execution_logs": tool_logs,
        "citations": citations,
        "agent_results": {"research_agent": {"keys": list(retrieved.keys())}},
        "timeline": [
            make_timeline_event(
                "Research Agent",
                "Retrieving financial records & policy documents",
                "completed",
                f"Retrieved {len(retrieved)} dataset(s)",
            )
        ],
    }
