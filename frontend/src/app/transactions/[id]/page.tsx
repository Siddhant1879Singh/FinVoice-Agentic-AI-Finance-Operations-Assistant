"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, CheckCircle2, FileText, Landmark, ReceiptText } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, CardHeader, CardTitle, Skeleton, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";
import type { CanonicalTransactionItem } from "@/types";

interface TxDetailPayload {
  transaction: CanonicalTransactionItem;
  source_records: Array<{
    id: string;
    source_type: string;
    external_id: string;
    summary_key: string;
    record_date: string;
    amount: string;
    currency: string;
    counterparty: string;
    canonical_entity?: string | null;
    reference_id?: string | null;
    normalization_notes: string[];
  }>;
  decisions: Array<{
    id: string;
    record_key: string;
    status: string;
    stage_resolved?: string | null;
    matched_with_ids: string[];
    confidence: number;
    rationale: string;
    validation_result?: { is_valid: boolean; failed_checks: string[]; notes: string[] } | null;
    raw_scores: Record<string, number>;
  }>;
  audit_events: Array<{
    id: string;
    record_id: string;
    stage: string;
    event: string;
    decision: string;
    score?: number | null;
    rationale?: string | null;
    created_at: string;
  }>;
}

function TransactionDetailContent() {
  const params = useParams<{ id: string }>();
  const txId = params?.id;
  const [data, setData] = useState<TxDetailPayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!txId) return;
    let active = true;
    apiFetch<TxDetailPayload>(`/api/reconciliation/transactions/${txId}`)
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load transaction detail");
      });
    return () => {
      active = false;
    };
  }, [txId]);

  const tx = data?.transaction;

  return (
    <div className="space-y-6">
        <div className="flex items-center gap-3">
          <Link href="/transactions" className="rounded-lg border border-[#E5E7E2] bg-white p-2 text-[#4A534C] hover:bg-[#F3F4F0]">
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#202722]">
              {tx ? `Canonical Transaction ${tx.canonical_key}` : "Transaction Detail"}
            </h1>
            <p className="text-xs text-[#737B75]">
              Source-to-canonical lineage, deterministic validation checks, and decision audit trail.
            </p>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-xs text-[#B91C1C]">{error}</div>
        )}

        {!data && !error && <Skeleton className="h-64" />}

        {data && tx && (
          <>
            {/* Canonical Summary */}
            <Card>
              <CardContent className="p-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
                <div>
                  <div className="text-[11px] text-[#737B75]">CANONICAL AMOUNT</div>
                  <div className="text-xl font-semibold text-[#166534] mt-1 tabular-nums">
                    {formatCurrency(tx.canonical_amount, tx.currency)}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#737B75]">COUNTERPARTY</div>
                  <div className="text-sm font-semibold text-[#202722] mt-1">{tx.counterparty}</div>
                  {tx.canonical_entity && (
                    <div className="text-[11px] text-[#737B75]">{tx.canonical_entity}</div>
                  )}
                </div>
                <div>
                  <div className="text-[11px] text-[#737B75]">TRANSACTION DATE</div>
                  <div className="text-sm font-medium text-[#202722] mt-1">{tx.transaction_date}</div>
                </div>
                <div>
                  <div className="text-[11px] text-[#737B75]">MATCH METHOD</div>
                  <div className="mt-1 flex items-center gap-2">
                    <Badge tone={statusTone(tx.match_stage)}>{tx.match_stage}</Badge>
                    <span className="text-xs font-medium text-[#202722]">{(tx.confidence * 100).toFixed(0)}%</span>
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#737B75]">STATUS</div>
                  <div className="mt-1 flex items-center gap-2">
                    <Badge tone={statusTone(tx.reconciliation_status)}>{tx.reconciliation_status}</Badge>
                    {tx.validation_passed && <CheckCircle2 className="h-4 w-4 text-[#166534]" />}
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* 3-Column Linked Source Records */}
            <div>
              <h2 className="text-sm font-semibold text-[#202722] mb-3">Linked Source Records</h2>
              <div className="grid gap-4 md:grid-cols-3">
                {(
                  [
                    { type: "LEDGER", title: "General Ledger", icon: FileText },
                    { type: "BANK", title: "Bank Statement", icon: Landmark },
                    { type: "INVOICE", title: "Supplier Invoice", icon: ReceiptText },
                  ] as const
                ).map((col) => {
                  const recs = data.source_records.filter((r) => r.source_type === col.type);
                  const Icon = col.icon;
                  return (
                    <Card key={col.type}>
                      <CardHeader className="pb-2">
                        <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider text-[#737B75]">
                          <Icon className="h-3.5 w-3.5 text-[#166534]" />
                          {col.title}
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-3">
                        {recs.length === 0 ? (
                          <div className="rounded-lg border border-dashed border-[#E5E7E2] p-4 text-center text-xs text-[#8C948E]">
                            No {col.type.toLowerCase()} record linked
                          </div>
                        ) : (
                          recs.map((r) => (
                            <div key={r.id} className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3 space-y-1.5 text-xs">
                              <div className="flex items-center justify-between">
                                <span className="font-mono font-semibold text-[#202722]">{r.summary_key}</span>
                                <span className="font-semibold text-[#202722] tabular-nums">
                                  {formatCurrency(r.amount, r.currency)}
                                </span>
                              </div>
                              <div className="text-[#4A534C]">{r.counterparty}</div>
                              <div className="flex items-center justify-between text-[11px] text-[#737B75]">
                                <span>Date: {r.record_date}</span>
                                <span>Ref: {r.reference_id || "—"}</span>
                              </div>
                              {r.normalization_notes.length > 0 && (
                                <div className="text-[10px] text-[#166534] pt-1 border-t border-[#E5E7E2]">
                                  {r.normalization_notes.join(" · ")}
                                </div>
                              )}
                            </div>
                          ))
                        )}
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            </div>

            {/* Decisions & Validation */}
            <Card>
              <CardHeader>
                <CardTitle>Decision Accounting & Deterministic Validation</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {data.decisions.map((d) => (
                  <div key={d.id} className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3.5 text-xs space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold">{d.record_key}</span>
                        <Badge tone={statusTone(d.status)}>{d.status}</Badge>
                        {d.stage_resolved && <Badge tone="default">{d.stage_resolved}</Badge>}
                      </div>
                      <span className="text-[#737B75]">Confidence: {(d.confidence * 100).toFixed(1)}%</span>
                    </div>
                    <p className="text-[#4A534C]">{d.rationale}</p>
                    {d.validation_result && (
                      <div className="text-[11px] text-[#166534]">
                        {d.validation_result.notes.join(" · ")}
                      </div>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>

            {/* Audit Events */}
            <Card>
              <CardHeader>
                <CardTitle>Audit Events</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="divide-y divide-[#E5E7E2]">
                  {data.audit_events.map((ev) => (
                    <div key={ev.id} className="py-2.5 flex items-center justify-between text-xs gap-4">
                      <div className="flex items-center gap-2 min-w-0">
                        <Badge tone="default" className="font-mono text-[10px]">{ev.stage}</Badge>
                        <span className="font-medium text-[#202722]">{ev.event}</span>
                        <span className="text-[#737B75] truncate">{ev.rationale}</span>
                      </div>
                      <span className="text-[11px] text-[#737B75] shrink-0">{formatDate(ev.created_at)}</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </>
        )}
      </div>
  );
}

export default function TransactionDetailPage() {
  return (
    <AppShell>
      <Suspense fallback={<Skeleton className="h-64" />}>
        <TransactionDetailContent />
      </Suspense>
    </AppShell>
  );
}
