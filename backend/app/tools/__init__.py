"""Initialize and register all 17 FinVoice financial tools."""

from app.tools.base import AGENT_TOOL_PERMISSIONS, ToolExecutionResponse, tool_registry
from app.tools.communication_tools import register_communication_tools
from app.tools.governance_tools import register_governance_tools
from app.tools.invoice_tools import register_invoice_tools
from app.tools.payment_tools import register_payment_tools
from app.tools.procurement_tools import register_procurement_tools
from app.tools.reconciliation_tools import register_reconciliation_tools
from app.tools.vendor_tools import register_vendor_tools


def register_all_tools() -> None:
    register_invoice_tools()
    register_vendor_tools()
    register_payment_tools()
    register_procurement_tools()
    register_reconciliation_tools()
    register_communication_tools()
    register_governance_tools()


register_all_tools()

__all__ = ["tool_registry", "ToolExecutionResponse", "AGENT_TOOL_PERMISSIONS", "register_all_tools"]
