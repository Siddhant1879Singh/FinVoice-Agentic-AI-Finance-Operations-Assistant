"""Typed tool registry, agent-level tool permission boundaries, retries, and execution logging."""

from dataclasses import dataclass
import time
from typing import Any, Callable, Type

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.errors import ApprovalRequiredError, PermissionDeniedError
from app.core.logging import get_logger
from app.database.models import AgentExecution, ToolExecution

logger = get_logger(__name__)

# Explicit permission matrix restricting which tools each agent may invoke
AGENT_TOOL_PERMISSIONS: dict[str, set[str]] = {
    "research_agent": {
        "search_invoices",
        "get_invoice_details",
        "search_vendors",
        "get_vendor_details",
        "get_payment_history",
        "search_purchase_orders",
        "get_goods_receipts",
        "search_finance_policies",
        "get_latest_reconciliation_summary",
        "query_canonical_transactions",
        "query_reconciliation_exceptions",
        "query_superseded_proposals",
    },
    "finance_agent": {
        "calculate_outstanding_balance",
        "get_overdue_invoices",
        "detect_duplicate_invoices",
        "generate_financial_summary",
        "get_payment_history",
        "get_invoice_details",
        "get_latest_reconciliation_summary",
        "query_canonical_transactions",
        "query_reconciliation_exceptions",
        "query_superseded_proposals",
    },
    "compliance_agent": {
        "get_invoice_details",
        "get_payment_history",
        "search_finance_policies",
        "request_approval",
        "record_audit_event",
    },
    "communication_agent": {
        "draft_email",
        "send_email",
        "request_approval",
        "record_audit_event",
    },
    "invoice_agent": {
        "reconcile_invoice",
        "detect_duplicate_invoices",
        "search_purchase_orders",
        "get_goods_receipts",
        "get_invoice_details",
        "record_audit_event",
        "get_latest_reconciliation_summary",
        "query_canonical_transactions",
        "query_reconciliation_exceptions",
        "query_superseded_proposals",
        "run_multi_source_reconciliation",
    },
    "system": {
        "search_invoices",
        "get_invoice_details",
        "search_vendors",
        "get_vendor_details",
        "get_payment_history",
        "calculate_outstanding_balance",
        "get_overdue_invoices",
        "search_purchase_orders",
        "get_goods_receipts",
        "reconcile_invoice",
        "detect_duplicate_invoices",
        "generate_financial_summary",
        "search_finance_policies",
        "draft_email",
        "send_email",
        "request_approval",
        "record_audit_event",
        "get_latest_reconciliation_summary",
        "query_canonical_transactions",
        "query_reconciliation_exceptions",
        "query_superseded_proposals",
        "run_multi_source_reconciliation",
    },
}


class ToolExecutionResponse(BaseModel):
    tool_name: str
    success: bool
    data: dict[str, Any] | list[Any] | None = None
    error: str | None = None
    execution_time_ms: float = 0.0


@dataclass
class RegisteredTool:
    name: str
    description: str
    is_write: bool
    input_schema: Type[BaseModel]
    output_schema: Type[BaseModel]
    handler: Callable[[Session, BaseModel, dict[str, Any]], BaseModel]


class ToolRegistry:
    """Central registry enforcing Pydantic validation, permission checks, retries, and DB logging."""

    def __init__(self):
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[str]:
        return sorted(self._tools.keys())

    def get(self, name: str) -> RegisteredTool:
        if name not in self._tools:
            raise ValueError(f"Unknown tool: {name}")
        return self._tools[name]

    def execute(
        self,
        db: Session,
        agent_name: str,
        tool_name: str,
        raw_input: dict[str, Any],
        *,
        context: dict[str, Any] | None = None,
        execution_id: str | None = None,
        max_retries: int = 1,
    ) -> ToolExecutionResponse:
        ctx = context or {}
        allowed = AGENT_TOOL_PERMISSIONS.get(agent_name, set())
        if tool_name not in allowed:
            msg = f"Agent '{agent_name}' is not permitted to call tool '{tool_name}'."
            self._log_tool_db(db, execution_id, tool_name, "blocked", 0.0, msg)
            raise PermissionDeniedError(msg)

        tool = self.get(tool_name)
        if tool.is_write and ctx.get("user_role") == "viewer":
            msg = "Viewer role is prohibited from triggering write tools."
            self._log_tool_db(db, execution_id, tool_name, "blocked", 0.0, msg)
            raise PermissionDeniedError(msg)

        started = time.perf_counter()
        last_error: str | None = None
        for attempt in range(max_retries + 1):
            try:
                validated_in = tool.input_schema.model_validate(raw_input)
                result_model = tool.handler(db, validated_in, ctx)
                validated_out = tool.output_schema.model_validate(result_model.model_dump())
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                self._log_tool_db(db, execution_id, tool_name, "success", elapsed_ms, None)
                return ToolExecutionResponse(
                    tool_name=tool_name,
                    success=True,
                    data=validated_out.model_dump(mode="json"),
                    execution_time_ms=round(elapsed_ms, 2),
                )
            except PermissionDeniedError:
                raise
            except ApprovalRequiredError:
                raise
            except Exception as exc:
                last_error = str(exc)
                logger.warning("Tool %s attempt %d failed: %s", tool_name, attempt + 1, last_error)

        elapsed_ms = (time.perf_counter() - started) * 1000.0
        self._log_tool_db(db, execution_id, tool_name, "failed", elapsed_ms, last_error)
        return ToolExecutionResponse(
            tool_name=tool_name,
            success=False,
            error=last_error,
            execution_time_ms=round(elapsed_ms, 2),
        )

    @staticmethod
    def _log_tool_db(
        db: Session,
        execution_id: str | None,
        tool_name: str,
        status: str,
        elapsed_ms: float,
        error: str | None,
    ) -> None:
        if not execution_id:
            return
        # Ensure parent execution exists before inserting FK row
        if not db.get(AgentExecution, execution_id):
            return
        try:
            db.add(
                ToolExecution(
                    execution_id=execution_id,
                    tool_name=tool_name,
                    status=status,
                    execution_time=round(elapsed_ms / 1000.0, 4),
                    error=error,
                )
            )
            db.flush()
        except Exception:
            # During parallel LangGraph execution, session may be flushing; skip logging
            pass


tool_registry = ToolRegistry()
