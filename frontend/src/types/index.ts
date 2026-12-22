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

export interface OverviewReconciliationSummary {
  has_run: boolean;
  latest_run_id?: string | null;
  latest_run_name?: string | null;
  ledger_records: number;
  bank_transactions: number;
  invoice_records: number;
  reconciled_transactions: number;
  unmatched_transactions: number;
  pending_exceptions: number;
  total_canonical_value: string;
  matched_canonical_value: string;
  unresolved_canonical_value: string;
  reconciliation_success_rate: number;
  processing_time_ms: number;
  match_stage_distribution: Array<{ stage: string; count: number }>;
  exception_breakdown: Array<{ reason: string; count: number }>;
  ai_stats: {
    provider_mode: string;
    model: string;
    ai_matches: number;
    estimated_cost_usd: number;
  };
}

export interface OverviewAnalytics {
  total_invoices: number;
  pending_approvals: number;
  outstanding_by_currency: Record<string, string>;
  overdue_by_currency: Record<string, string>;
  payments_this_month_by_currency: Record<string, string>;
  status_distribution: Array<{ status: string; count: number }>;
  outstanding_by_vendor: Array<{ vendor_name: string; currency: string; outstanding: number }>;
  reconciliation?: OverviewReconciliationSummary;
  recent_activity: Array<{
    id: string;
    action: string;
    resource_type: string;
    resource_id: string;
    timestamp: string;
    details: Record<string, unknown>;
  }>;
}

export interface ReconciliationRunSummary {
  id: string;
  name: string;
  source_mode: string;
  status: string;
  idempotent_hit?: boolean;
  ai_provider_mode: string;
  ai_model: string;
  processing_time_ms: number;
  total_records: number;
  exact_matches: number;
  fuzzy_matches: number;
  ai_matches: number;
  exceptions_count: number;
  superseded_count: number;
  total_source_value: string;
  total_canonical_value: string;
  matched_canonical_value: string;
  unresolved_canonical_value: string;
  duplicate_value: string;
  ai_estimated_cost_usd: number;
  summary_json?: Record<string, unknown>;
  created_at: string;
}

export interface CanonicalTransactionItem {
  id: string;
  run_id: string;
  canonical_key: string;
  counterparty: string;
  canonical_entity?: string | null;
  transaction_date: string;
  canonical_amount: string;
  currency: string;
  reconciliation_status: "FULLY_RECONCILED" | "PARTIALLY_RECONCILED" | "UNRESOLVED" | string;
  match_stage: string;
  confidence: number;
  validation_passed: boolean;
  is_duplicate: boolean;
  exception_reason?: string | null;
  ledger_record_ids: string[];
  bank_record_ids: string[];
  invoice_record_ids: string[];
  source_record_keys: string[];
}

export interface ReconciliationExceptionItem {
  id: string;
  run_id: string;
  exception_code: string;
  record_key: string;
  source_type: string;
  record_date: string;
  amount: string;
  currency: string;
  counterparty: string;
  reason_code: string;
  severity: string;
  confidence: number;
  explanation: string;
  evidence: string[];
  closest_candidates: Array<{
    record_id: string;
    source: string;
    score: number;
    counterparty: string;
    amount: string;
    currency: string;
    date: string;
  }>;
  failed_validation_checks: string[];
  suggested_action: string;
  review_status: "OPEN" | "IN_REVIEW" | "RESOLVED" | "DISMISSED" | string;
  reviewer_id?: string | null;
  reviewer_note?: string | null;
  resolved_at?: string | null;
  created_at: string;
}

export interface ReconciliationAnalyticsResponse {
  live_operational: {
    total_runs: number;
    latest_run: ReconciliationRunSummary | null;
    run_history: Array<{
      id: string;
      name: string;
      source_mode: string;
      total_records: number;
      exact_matches: number;
      fuzzy_matches: number;
      ai_matches: number;
      exceptions_count: number;
      superseded_count: number;
      total_canonical_value: number;
      matched_canonical_value: number;
      unresolved_canonical_value: number;
      processing_time_ms: number;
      ai_estimated_cost_usd: number;
      created_at: string;
    }>;
  };
  offline_evaluation: {
    total_eval_runs: number;
    latest_benchmark: {
      id: string;
      name: string;
      seed: number;
      num_transactions: number;
      is_synthetic: boolean;
      metrics: Record<string, unknown>;
      created_at: string;
    } | null;
    history: Array<{
      id: string;
      name: string;
      seed: number;
      is_synthetic: boolean;
      precision: number;
      recall: number;
      f1_score: number;
      candidate_recall: number;
      exact_match_coverage: number;
      duplicate_escape_rate: number;
      critical_error_rate: number;
      silent_drop_count: number;
      created_at: string;
    }>;
  };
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
