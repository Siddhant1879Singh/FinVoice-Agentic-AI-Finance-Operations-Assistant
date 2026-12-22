"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertOctagon, CheckCircle2, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EmptyState,
  Input,
  Select,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";
import type { ReconciliationExceptionItem } from "@/types";

export default function ExceptionsPage() {
  const [items, setItems] = useState<ReconciliationExceptionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [reasonFilter, setReasonFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("OPEN");
  const [sourceFilter, setSourceFilter] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadExceptions = useCallback(async () => {
    const qs = new URLSearchParams({ page_size: "50" });
    if (reasonFilter) qs.set("reason_code", reasonFilter);
    if (severityFilter) qs.set("severity", severityFilter);
    if (statusFilter) qs.set("review_status", statusFilter);
    if (sourceFilter) qs.set("source_type", sourceFilter);
    const res = await apiFetch<{ items: ReconciliationExceptionItem[] }>(
      `/api/reconciliation/exceptions?${qs.toString()}`
    );
    setItems(res.items);
    setLoading(false);
  }, [reasonFilter, severityFilter, statusFilter, sourceFilter]);

  useEffect(() => {
    let active = true;
    const qs = new URLSearchParams({ page_size: "50" });
    if (reasonFilter) qs.set("reason_code", reasonFilter);
    if (severityFilter) qs.set("severity", severityFilter);
    if (statusFilter) qs.set("review_status", statusFilter);
    if (sourceFilter) qs.set("source_type", sourceFilter);
    apiFetch<{ items: ReconciliationExceptionItem[] }>(`/api/reconciliation/exceptions?${qs.toString()}`)
      .then((res) => {
        if (active) {
          setItems(res.items);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load exceptions");
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [reasonFilter, severityFilter, statusFilter, sourceFilter]);

  async function handleResolve(id: string, reviewStatus: "RESOLVED" | "IN_REVIEW" | "DISMISSED") {
    if (note.trim().length < 3) {
      setError("Please enter a reviewer rationale (minimum 3 characters).");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/api/reconciliation/exceptions/${id}/resolve`, {
        method: "POST",
        body: JSON.stringify({ review_status: reviewStatus, reviewer_note: note.trim() }),
      });
      setSelectedId(null);
      setNote("");
      await loadExceptions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update exception");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Exception Management Center</h1>
          <p className="text-xs text-[#737B75] mt-0.5">
            Inspect failed validations, ambiguous candidates, and duplicates with controlled human escalation.
          </p>
        </div>

        {error && (
          <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3.5 text-xs text-[#B91C1C]">{error}</div>
        )}

        {/* Filter Bar */}
        <Card>
          <CardContent className="p-3.5 flex flex-wrap items-center gap-3">
            <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="text-xs">
              <option value="">All Review Statuses</option>
              <option value="OPEN">Open</option>
              <option value="IN_REVIEW">In Review</option>
              <option value="RESOLVED">Resolved</option>
              <option value="DISMISSED">Dismissed</option>
            </Select>
            <Select value={reasonFilter} onChange={(e) => setReasonFilter(e.target.value)} className="text-xs">
              <option value="">All Reason Codes</option>
              <option value="NO_CANDIDATE">NO_CANDIDATE</option>
              <option value="AMBIGUOUS">AMBIGUOUS</option>
              <option value="LOW_CONFIDENCE">LOW_CONFIDENCE</option>
              <option value="LIKELY_DUPLICATE">LIKELY_DUPLICATE</option>
              <option value="VALIDATION_FAILED">VALIDATION_FAILED</option>
              <option value="SOURCE_MISSING">SOURCE_MISSING</option>
            </Select>
            <Select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)} className="text-xs">
              <option value="">All Severities</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </Select>
            <Select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)} className="text-xs">
              <option value="">All Sources</option>
              <option value="LEDGER">LEDGER</option>
              <option value="BANK">BANK</option>
              <option value="INVOICE">INVOICE</option>
            </Select>
          </CardContent>
        </Card>

        {loading ? (
          <Skeleton className="h-64" />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<CheckCircle2 className="h-8 w-8 text-[#166534]" />}
            title="No matching exceptions"
            description="Adjust filters or run a new multi-source reconciliation to inspect flagged items."
          />
        ) : (
          <div className="space-y-3">
            {items.map((ex) => (
              <Card key={ex.id}>
                <CardContent className="p-4 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <AlertOctagon className="h-4 w-4 text-[#B91C1C]" />
                        <span className="font-mono text-xs font-semibold text-[#202722]">{ex.record_key}</span>
                        <Badge tone={statusTone(ex.reason_code)}>{ex.reason_code}</Badge>
                        <Badge tone={statusTone(ex.severity)}>{ex.severity.toUpperCase()}</Badge>
                        <Badge tone={statusTone(ex.review_status)}>{ex.review_status}</Badge>
                      </div>
                      <div className="text-xs font-medium text-[#202722]">
                        {ex.counterparty} · {ex.record_date} · Source: {ex.source_type}
                      </div>
                      <p className="text-xs text-[#4A534C]">{ex.explanation}</p>
                    </div>
                    <div className="text-right">
                      <div className="text-base font-semibold text-[#202722] tabular-nums">
                        {formatCurrency(ex.amount, ex.currency)}
                      </div>
                      <div className="text-[11px] text-[#737B75]">Confidence: {(ex.confidence * 100).toFixed(0)}%</div>
                    </div>
                  </div>

                  {ex.failed_validation_checks.length > 0 && (
                    <div className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] p-2.5 text-xs text-[#B91C1C]">
                      <span className="font-semibold">Failed Validations: </span>
                      {ex.failed_validation_checks.join(" · ")}
                    </div>
                  )}

                  {ex.closest_candidates.length > 0 && (
                    <div className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3">
                      <div className="text-[11px] font-semibold text-[#737B75] mb-2">CLOSEST CANDIDATE RECORDS</div>
                      <div className="grid gap-2 sm:grid-cols-3">
                        {ex.closest_candidates.map((cand, i) => (
                          <div key={i} className="rounded-md border border-[#E5E7E2] bg-white p-2 text-[11px]">
                            <div className="font-mono font-semibold text-[#202722]">{cand.record_id}</div>
                            <div className="text-[#4A534C]">{cand.counterparty}</div>
                            <div className="flex justify-between text-[#737B75] mt-1">
                              <span>{formatCurrency(cand.amount, cand.currency)}</span>
                              <span>Score: {(cand.score * 100).toFixed(0)}%</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1 border-t border-[#E5E7E2]">
                    <div className="text-[11px] text-[#166534] font-medium flex items-center gap-1.5">
                      <ShieldAlert className="h-3.5 w-3.5" />
                      {ex.suggested_action}
                    </div>
                    {ex.review_status !== "RESOLVED" && ex.review_status !== "DISMISSED" ? (
                      <Button
                        variant="outline"
                        className="text-xs py-1"
                        onClick={() => {
                          setSelectedId(selectedId === ex.id ? null : ex.id);
                          setNote("");
                        }}
                      >
                        {selectedId === ex.id ? "Cancel" : "Review & Resolve"}
                      </Button>
                    ) : (
                      <div className="text-[11px] text-[#737B75]">
                        Note: {ex.reviewer_note || "Resolved"}
                      </div>
                    )}
                  </div>

                  {selectedId === ex.id && (
                    <div className="rounded-lg border border-[#D7DBD3] bg-[#FAFAF7] p-3 space-y-2.5">
                      <Input
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                        placeholder="Enter audit rationale for resolution (e.g., 'Confirmed bank wire fee variance of $18.50')..."
                        className="text-xs"
                      />
                      <div className="flex flex-wrap gap-2">
                        <Button disabled={busy} onClick={() => void handleResolve(ex.id, "RESOLVED")} className="text-xs py-1.5">
                          Mark Resolved
                        </Button>
                        <Button variant="secondary" disabled={busy} onClick={() => void handleResolve(ex.id, "IN_REVIEW")} className="text-xs py-1.5">
                          Mark In Review
                        </Button>
                        <Button variant="danger" disabled={busy} onClick={() => void handleResolve(ex.id, "DISMISSED")} className="text-xs py-1.5">
                          Dismiss
                        </Button>
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
