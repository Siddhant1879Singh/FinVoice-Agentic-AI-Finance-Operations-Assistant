"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Download,
  FileSpreadsheet,
  GitCompareArrows,
  Play,
  Sparkles,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  statusTone,
} from "@/components/ui/primitives";
import { API_BASE, apiFetch, getStoredToken } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";
import type {
  CanonicalTransactionItem,
  ReconciliationExceptionItem,
  ReconciliationRunSummary,
} from "@/types";

interface RunDetailResponse {
  run: ReconciliationRunSummary;
  canonical_transactions: CanonicalTransactionItem[];
  superseded_proposals: Array<{
    id: string;
    record_key: string;
    stage_resolved: string | null;
    matched_with_ids: string[];
    confidence: number;
    rationale: string;
    metadata: Record<string, unknown>;
  }>;
  exceptions: ReconciliationExceptionItem[];
  ai_verifications: Array<{
    id: string;
    pair_key: string;
    decision: string;
    confidence: number;
    rationale: string;
    evidence: string[];
    risk_flags: string[];
    provider_mode: string;
    model_used: string;
    latency_ms: number;
    cost_usd: number;
  }>;
}

interface CsvPreview {
  source: string;
  filename: string;
  row_count: number;
  columns: string[];
  preview: Array<Record<string, string>>;
}

export default function ReconciliationWorkspacePage() {
  const [runs, setRuns] = useState<ReconciliationRunSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [detail, setDetail] = useState<RunDetailResponse | null>(null);
  const [activeTab, setActiveTab] = useState<"canonical" | "exceptions" | "superseded" | "ai">("canonical");

  const [ledgerFile, setLedgerFile] = useState<File | null>(null);
  const [bankFile, setBankFile] = useState<File | null>(null);
  const [invoiceFile, setInvoiceFile] = useState<File | null>(null);
  const [runName, setRunName] = useState("Multi-Source Reconciliation Run");
  const [previews, setPreviews] = useState<Record<string, CsvPreview>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadRunDetail = useCallback(async (runId: string) => {
    const res = await apiFetch<RunDetailResponse>(`/api/reconciliation/runs/${runId}`);
    setDetail(res);
  }, []);

  const loadRuns = useCallback(async () => {
    const res = await apiFetch<{ count: number; runs: ReconciliationRunSummary[] }>("/api/reconciliation/runs");
    setRuns(res.runs);
    if (res.runs.length > 0 && !selectedRunId) {
      setSelectedRunId(res.runs[0].id);
      await loadRunDetail(res.runs[0].id);
    }
  }, [selectedRunId, loadRunDetail]);

  useEffect(() => {
    let active = true;
    apiFetch<{ count: number; runs: ReconciliationRunSummary[] }>("/api/reconciliation/runs")
      .then(async (res) => {
        if (!active) return;
        setRuns(res.runs);
        if (res.runs.length > 0) {
          setSelectedRunId(res.runs[0].id);
          const d = await apiFetch<RunDetailResponse>(`/api/reconciliation/runs/${res.runs[0].id}`);
          if (active) setDetail(d);
        }
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load runs");
      });
    return () => {
      active = false;
    };
  }, []);

  async function validateFile(source: "LEDGER" | "BANK" | "INVOICE", file: File) {
    setError(null);
    const form = new FormData();
    form.append("source", source);
    form.append("file", file);
    try {
      const res = await apiFetch<CsvPreview>("/api/reconciliation/validate-csv", {
        method: "POST",
        body: form,
      });
      setPreviews((prev) => ({ ...prev, [source]: res }));
    } catch (err) {
      setError(err instanceof Error ? err.message : `Invalid ${source} CSV`);
    }
  }

  async function handleRunCsv() {
    if (!ledgerFile && !bankFile && !invoiceFile) {
      setError("Please select at least one CSV file (Ledger, Bank, or Invoice).");
      return;
    }
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const form = new FormData();
      form.append("name", runName);
      if (ledgerFile) form.append("ledger_file", ledgerFile);
      if (bankFile) form.append("bank_file", bankFile);
      if (invoiceFile) form.append("invoice_file", invoiceFile);
      const created = await apiFetch<ReconciliationRunSummary>("/api/reconciliation/run-csv", {
        method: "POST",
        body: form,
      });
      setStatusMsg(`Completed CSV reconciliation (${created.total_records} records processed in ${created.processing_time_ms} ms).`);
      setSelectedRunId(created.id);
      await loadRuns();
      await loadRunDetail(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV reconciliation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleRunDatabase() {
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const created = await apiFetch<ReconciliationRunSummary>("/api/reconciliation/run-database", {
        method: "POST",
        body: JSON.stringify({ name: "Live FinVoice Ledger-Bank-Invoice Run" }),
      });
      setStatusMsg(`Completed Live DB reconciliation (${created.total_records} records in ${created.processing_time_ms} ms).`);
      setSelectedRunId(created.id);
      await loadRuns();
      await loadRunDetail(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Database reconciliation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleDownloadReport(runId: string) {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/api/reconciliation/runs/${runId}/report`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `finvoice_reconciliation_${runId.slice(0, 8)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const run = detail?.run;

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#202722]">
              Multi-Source Reconciliation Workspace
            </h1>
            <p className="text-xs text-[#737B75] mt-0.5">
              Reconcile General Ledger, Bank Statements, and Supplier Invoices with deterministic controls & canonical accounting.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Button variant="outline" onClick={() => void handleRunDatabase()} disabled={busy} className="text-xs">
              <Database className="h-3.5 w-3.5" />
              Run on Live DB
            </Button>
            {run && (
              <Button variant="secondary" onClick={() => void handleDownloadReport(run.id)} className="text-xs">
                <Download className="h-3.5 w-3.5" />
                Export CSV Report
              </Button>
            )}
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3.5 text-xs text-[#B91C1C]">
            {error}
          </div>
        )}
        {statusMsg && (
          <div className="rounded-xl border border-[#BBF7D0] bg-[#ECFDF5] p-3.5 text-xs text-[#166534]">
            {statusMsg}
          </div>
        )}

        {/* CSV Upload & Validation Panel */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Upload className="h-4 w-4 text-[#166534]" />
              Upload Multi-Source CSV Datasets
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 md:grid-cols-4">
              <div>
                <label className="block text-[11px] font-medium text-[#737B75] mb-1">Run Name</label>
                <Input value={runName} onChange={(e) => setRunName(e.target.value)} placeholder="Run label" />
              </div>

              {(
                [
                  { key: "LEDGER", label: "Ledger CSV", file: ledgerFile, setter: setLedgerFile, cols: "ledger_id, posting_date, amount, vendor_account" },
                  { key: "BANK", label: "Bank CSV", file: bankFile, setter: setBankFile, cols: "transaction_id, value_date, settled_amount, statement_narrative" },
                  { key: "INVOICE", label: "Invoice CSV", file: invoiceFile, setter: setInvoiceFile, cols: "internal_invoice_id, invoice_date, total_amount, supplier_name" },
                ] as const
              ).map((src) => (
                <div key={src.key} className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-semibold text-[#202722]">{src.label}</span>
                    {previews[src.key] && (
                      <Badge tone="success" className="text-[10px]">
                        {previews[src.key].row_count} rows valid
                      </Badge>
                    )}
                  </div>
                  <input
                    type="file"
                    accept=".csv"
                    onChange={(e) => {
                      const f = e.target.files?.[0] || null;
                      src.setter(f);
                      if (f) void validateFile(src.key, f);
                    }}
                    className="block w-full text-[11px] text-[#4A534C] file:mr-2 file:rounded-md file:border file:border-[#D7DBD3] file:bg-white file:px-2 file:py-1 file:text-[11px] file:font-medium file:text-[#202722] cursor-pointer"
                  />
                  <div className="mt-1 text-[10px] text-[#8C948E] truncate" title={src.cols}>
                    Req: {src.cols}
                  </div>
                </div>
              ))}
            </div>

            {Object.keys(previews).length > 0 && (
              <div className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3">
                <div className="text-[11px] font-semibold text-[#202722] mb-2 flex items-center gap-1.5">
                  <FileSpreadsheet className="h-3.5 w-3.5 text-[#166534]" />
                  Validated CSV Schema Previews
                </div>
                <div className="grid gap-3 md:grid-cols-3">
                  {Object.values(previews).map((p) => (
                    <div key={p.source} className="rounded-md border border-[#E5E7E2] bg-white p-2.5 text-[11px]">
                      <div className="font-semibold text-[#202722]">{p.source} ({p.row_count} rows)</div>
                      <div className="text-[#737B75] truncate mt-0.5">{p.columns.join(", ")}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="flex items-center justify-between pt-1">
              <div className="text-[11px] text-[#737B75]">
                Pipeline stages: Normalization → Multi-Signal Blocking → Exact → RapidFuzz → AI Verification → Deterministic Validation → Collision Resolution
              </div>
              <Button onClick={() => void handleRunCsv()} disabled={busy} className="text-xs">
                <Play className="h-3.5 w-3.5" />
                {busy ? "Running Pipeline..." : "Run Reconciliation"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Run Selector & Metrics */}
        {runs.length === 0 ? (
          <EmptyState
            icon={<GitCompareArrows className="h-8 w-8" />}
            title="No reconciliation runs yet"
            description="Upload Ledger/Bank/Invoice CSVs above or click 'Run on Live DB' to reconcile existing FinVoice invoices and payments."
            action={
              <Button onClick={() => void handleRunDatabase()} disabled={busy} className="text-xs">
                <Database className="h-3.5 w-3.5" />
                Run Live DB Reconciliation
              </Button>
            }
          />
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-[#737B75]">Active Run:</span>
                <select
                  value={selectedRunId || ""}
                  onChange={(e) => {
                    setSelectedRunId(e.target.value);
                    void loadRunDetail(e.target.value);
                  }}
                  className="rounded-lg border border-[#D7DBD3] bg-white px-3 py-1.5 text-xs font-medium text-[#202722]"
                >
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} ({r.source_mode}) — {formatDate(r.created_at)}
                    </option>
                  ))}
                </select>
              </div>
              {run && (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <Badge tone="default">Mode: {run.ai_provider_mode}</Badge>
                  <Badge tone="success">Exact: {run.exact_matches}</Badge>
                  <Badge tone="info">Fuzzy: {run.fuzzy_matches}</Badge>
                  <Badge tone="warning">AI: {run.ai_matches}</Badge>
                  <Badge tone="danger">Exceptions: {run.exceptions_count}</Badge>
                  <Badge tone="warning">Superseded: {run.superseded_count}</Badge>
                </div>
              )}
            </div>

            {run && (
              <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
                <Card>
                  <CardContent className="p-4">
                    <div className="text-[11px] text-[#737B75] font-medium">SOURCE RECORD VALUE</div>
                    <div className="mt-1 text-lg font-semibold text-[#202722] tabular-nums">
                      {formatCurrency(run.total_source_value, "USD")}
                    </div>
                    <div className="text-[11px] text-[#737B75]">Raw sum across {run.total_records} records</div>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-4">
                    <div className="text-[11px] text-[#737B75] font-medium">CANONICAL VALUE (DE-DUPED)</div>
                    <div className="mt-1 text-lg font-semibold text-[#166534] tabular-nums">
                      {formatCurrency(run.total_canonical_value, "USD")}
                    </div>
                    <div className="text-[11px] text-[#737B75]">Double-counting prevented</div>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-4">
                    <div className="text-[11px] text-[#737B75] font-medium">MATCHED CANONICAL</div>
                    <div className="mt-1 text-lg font-semibold text-[#202722] tabular-nums">
                      {formatCurrency(run.matched_canonical_value, "USD")}
                    </div>
                    <div className="text-[11px] text-[#737B75]">Passed deterministic validation</div>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-4">
                    <div className="text-[11px] text-[#737B75] font-medium">UNRESOLVED VALUE</div>
                    <div className="mt-1 text-lg font-semibold text-[#B45309] tabular-nums">
                      {formatCurrency(run.unresolved_canonical_value, "USD")}
                    </div>
                    <div className="text-[11px] text-[#737B75]">Duplicate value: {formatCurrency(run.duplicate_value, "USD")}</div>
                  </CardContent>
                </Card>
              </div>
            )}

            {/* Tabs */}
            <div className="flex items-center gap-1 border-b border-[#E5E7E2]">
              {(
                [
                  { id: "canonical", label: `Canonical Matches (${detail?.canonical_transactions.length ?? 0})` },
                  { id: "exceptions", label: `Exceptions (${detail?.exceptions.length ?? 0})` },
                  { id: "superseded", label: `Superseded Proposals (${detail?.superseded_proposals.length ?? 0})` },
                  { id: "ai", label: `AI Verifications (${detail?.ai_verifications.length ?? 0})` },
                ] as const
              ).map((t) => (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id)}
                  className={`px-4 py-2.5 text-xs font-medium border-b-2 transition-colors cursor-pointer ${
                    activeTab === t.id
                      ? "border-[#166534] text-[#166534]"
                      : "border-transparent text-[#737B75] hover:text-[#202722]"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {detail && activeTab === "canonical" && (
              <Card>
                <CardContent className="p-0 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[#E5E7E2] bg-[#FAFAF7] text-[11px] font-semibold text-[#737B75]">
                      <tr>
                        <th className="px-4 py-3">Canonical ID</th>
                        <th className="px-4 py-3">Counterparty</th>
                        <th className="px-4 py-3">Date</th>
                        <th className="px-4 py-3">Amount</th>
                        <th className="px-4 py-3">Ledger</th>
                        <th className="px-4 py-3">Bank</th>
                        <th className="px-4 py-3">Invoice</th>
                        <th className="px-4 py-3">Stage</th>
                        <th className="px-4 py-3">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E5E7E2]">
                      {detail.canonical_transactions.map((tx) => (
                        <tr key={tx.id} className="hover:bg-[#FAFAF7]">
                          <td className="px-4 py-3 font-mono font-medium">
                            <Link href={`/transactions/${tx.id}`} className="text-[#166534] hover:underline">
                              {tx.canonical_key}
                            </Link>
                          </td>
                          <td className="px-4 py-3 font-medium text-[#202722]">{tx.counterparty}</td>
                          <td className="px-4 py-3 text-[#737B75]">{tx.transaction_date}</td>
                          <td className="px-4 py-3 font-semibold tabular-nums">
                            {formatCurrency(tx.canonical_amount, tx.currency)}
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px] text-[#4A534C]">
                            {tx.ledger_record_ids.join(", ") || "—"}
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px] text-[#4A534C]">
                            {tx.bank_record_ids.join(", ") || "—"}
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px] text-[#4A534C]">
                            {tx.invoice_record_ids.join(", ") || "—"}
                          </td>
                          <td className="px-4 py-3">
                            <Badge tone={statusTone(tx.match_stage)}>{tx.match_stage}</Badge>
                          </td>
                          <td className="px-4 py-3">
                            <Badge tone={statusTone(tx.reconciliation_status)}>{tx.reconciliation_status}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </CardContent>
              </Card>
            )}

            {detail && activeTab === "exceptions" && (
              <div className="space-y-3">
                {detail.exceptions.length === 0 ? (
                  <Card>
                    <CardContent className="p-6 text-center text-xs text-[#737B75]">
                      <CheckCircle2 className="h-6 w-6 text-[#166534] mx-auto mb-2" />
                      Zero exceptions in this reconciliation run.
                    </CardContent>
                  </Card>
                ) : (
                  detail.exceptions.map((ex) => (
                    <Card key={ex.id}>
                      <CardContent className="p-4 flex flex-wrap items-start justify-between gap-4">
                        <div className="space-y-1.5 max-w-2xl">
                          <div className="flex items-center gap-2">
                            <Badge tone={statusTone(ex.reason_code)}>{ex.reason_code}</Badge>
                            <span className="font-mono text-xs font-semibold text-[#202722]">{ex.record_key}</span>
                            <span className="text-xs text-[#737B75]">· {ex.counterparty}</span>
                          </div>
                          <p className="text-xs text-[#4A534C]">{ex.explanation}</p>
                          <p className="text-[11px] text-[#166534] font-medium">Suggested: {ex.suggested_action}</p>
                        </div>
                        <div className="text-right space-y-1">
                          <div className="text-sm font-semibold text-[#202722] tabular-nums">
                            {formatCurrency(ex.amount, ex.currency)}
                          </div>
                          <Link href="/exceptions" className="text-xs text-[#166534] hover:underline block">
                            Review in Exception Center →
                          </Link>
                        </div>
                      </CardContent>
                    </Card>
                  ))
                )}
              </div>
            )}

            {detail && activeTab === "superseded" && (
              <Card>
                <CardContent className="p-0 overflow-x-auto">
                  {detail.superseded_proposals.length === 0 ? (
                    <div className="p-6 text-center text-xs text-[#737B75]">
                      No competing proposals were superseded in this run.
                    </div>
                  ) : (
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[#E5E7E2] bg-[#FAFAF7] text-[11px] font-semibold text-[#737B75]">
                        <tr>
                          <th className="px-4 py-3">Losing Record</th>
                          <th className="px-4 py-3">Proposed Partner</th>
                          <th className="px-4 py-3">Score</th>
                          <th className="px-4 py-3">Winning Candidate</th>
                          <th className="px-4 py-3">Rationale</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E5E7E2]">
                        {detail.superseded_proposals.map((sp) => (
                          <tr key={sp.id}>
                            <td className="px-4 py-3 font-mono font-medium">{sp.record_key}</td>
                            <td className="px-4 py-3 font-mono">{sp.matched_with_ids.join(", ")}</td>
                            <td className="px-4 py-3">{(sp.confidence * 100).toFixed(1)}%</td>
                            <td className="px-4 py-3 font-mono text-[#166534]">
                              {String(sp.metadata?.winning_candidate || "—")}
                            </td>
                            <td className="px-4 py-3 text-[#4A534C]">{sp.rationale}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </CardContent>
              </Card>
            )}

            {detail && activeTab === "ai" && (
              <div className="space-y-3">
                {detail.ai_verifications.length === 0 ? (
                  <Card>
                    <CardContent className="p-6 text-center text-xs text-[#737B75]">
                      All candidates were resolved deterministically (Exact or High-Confidence Fuzzy) without requiring AI verification.
                    </CardContent>
                  </Card>
                ) : (
                  detail.ai_verifications.map((ai) => (
                    <Card key={ai.id}>
                      <CardContent className="p-4 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <Sparkles className="h-3.5 w-3.5 text-[#166534]" />
                            <span className="font-mono text-xs font-semibold text-[#202722]">{ai.pair_key}</span>
                            <Badge tone={ai.decision === "MATCH" ? "success" : "danger"}>{ai.decision}</Badge>
                            <Badge tone="default">{(ai.confidence * 100).toFixed(0)}% conf</Badge>
                          </div>
                          <div className="text-[11px] text-[#737B75]">
                            {ai.provider_mode} · {ai.model_used} · {ai.latency_ms.toFixed(1)} ms · ${ai.cost_usd.toFixed(5)}
                          </div>
                        </div>
                        <p className="text-xs text-[#4A534C]">{ai.rationale}</p>
                        {ai.risk_flags.length > 0 && (
                          <div className="flex items-center gap-1.5 text-[11px] text-[#B91C1C]">
                            <AlertTriangle className="h-3.5 w-3.5" />
                            {ai.risk_flags.join(" · ")}
                          </div>
                        )}
                      </CardContent>
                    </Card>
                  ))
                )}
              </div>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
