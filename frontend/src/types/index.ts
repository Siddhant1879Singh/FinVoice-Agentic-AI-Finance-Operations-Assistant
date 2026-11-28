export type UserRole = "admin" | "finance_manager" | "finance_analyst" | "viewer";

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  created_at?: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface InvoiceListItem {
  id: string;
  invoice_number: string;
  vendor_id: string;
  vendor_name: string;
  invoice_date: string;
  due_date: string;
  total_amount: string;
  tax_amount: string;
  paid_amount: string;
  outstanding_amount: string;
  days_overdue: number;
  currency: string;
  status: string;
  reconciliation_status: string;
  po_number?: string | null;
}

export interface PaginatedInvoicesResponse {
  items: InvoiceListItem[];
  meta: {
    total: number;
    page: number;
    page_size: number;
  };
}

export interface InvoiceLineItem {
  id: string;
  description: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  total: string;
}

export interface PaymentRecord {
  id: string;
  invoice_id: string;
  amount: string;
  currency: string;
  payment_date: string;
  transaction_reference: string;
  status: string;
}

export interface ReconciliationRecord {
  id: string;
  invoice_id: string;
  purchase_order_id?: string | null;
  match_status: string;
  discrepancies: { items?: Array<{ type: string; severity: string; message: string }> };
  summary: string;
  created_at: string;
}

export interface InvoiceDetailResponse extends InvoiceListItem {
  document_path?: string | null;
  notes?: string | null;
  line_items: InvoiceLineItem[];
  payments: PaymentRecord[];
  reconciliations: ReconciliationRecord[];
}

export interface VendorListItem {
  id: string;
  name: string;
  email: string;
  contact_person?: string | null;
  tax_identifier?: string | null;
  status: string;
  invoice_count?: number;
  outstanding_by_currency?: Record<string, string>;
}

export interface ApprovalItem {
  id: string;
  requested_by: string;
  requester_name?: string | null;
  operation_type: string;
  resource_type: string;
  resource_id: string;
  payload: Record<string, unknown>;
  approval_status: "pending" | "approved" | "rejected" | "expired";
  approved_by?: string | null;
  approver_name?: string | null;
  resolution_note?: string | null;
  expires_at: string;
  resolved_at?: string | null;
  created_at: string;
}

export interface TimelineEvent {
  agent: string;
  task: string;
  status: string;
  details?: string;
}

export interface Citation {
  document_id?: string;
  document_title?: string;
  section_title?: string;
  content?: string;
  score?: number;
  version?: number;
}

export interface ChatResponse {
  conversation_id: string;
  message_id: string;
  detected_intent: string;
  task_status: string;
  final_response: string;
  timeline: TimelineEvent[];
  citations: Citation[];
  financial_calculations: Record<string, unknown>;
  approval_request?: Record<string, unknown> | null;
  tool_execution_logs: Array<Record<string, unknown>>;
}

export interface OverviewAnalytics {
  total_invoices: number;
  pending_approvals: number;
  outstanding_by_currency: Record<string, string>;
  overdue_by_currency: Record<string, string>;
  payments_this_month_by_currency: Record<string, string>;
  status_distribution: Array<{ status: string; count: number }>;
  outstanding_by_vendor: Array<{ vendor_name: string; currency: string; outstanding: number }>;
  recent_activity: Array<{
    id: string;
    action: string;
    resource_type: string;
    resource_id: string;
    timestamp: string;
    details: Record<string, unknown>;
  }>;
}

export interface VoiceSessionResponse {
  session_id: string;
  room_name: string;
  participant_name: string;
  token?: string | null;
  livekit_url?: string | null;
  mode: "livekit" | "websocket_fallback";
  stt_provider: string;
  tts_provider: string;
  created_at: string;
}
