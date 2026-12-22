"use client";

import React, { useEffect, useState } from "react";
import { BarChart3, FlaskConical, Play, ShieldCheck } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";
import type { ReconciliationAnalyticsResponse } from "@/types";

export default function AnalyticsPage() {
  const [reconAnalytics, setReconAnalytics] = useState<ReconciliationAnalyticsResponse | null>(null);
  const [vendorSpend, setVendorSpend] = useState<Array<{ vendor_name: string; invoiced: number; paid: number; outstanding: number }>>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    const [ra, vs] = await Promise.all([
      apiFetch<ReconciliationAnalyticsResponse>("/api/reconciliation/analytics"),
      apiFetch<{ vendors: Array<{ vendor_name: string; invoiced: number; paid: number; outstanding: number }> }>(
        "/api/analytics/vendors"
      ),
    ]);
    setReconAnalytics(ra);
    setVendorSpend(vs.vendors);
  }

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<ReconciliationAnalyticsResponse>("/api/reconciliation/analytics"),
      apiFetch<{ vendors: Array<{ vendor_name: string; invoiced: number; paid: number; outstanding: number }> }>(
        "/api/analytics/vendors"
      ),
    ])
      .then(([ra, vs]) => {
        if (!active) return;
        setReconAnalytics(ra);
        setVendorSpend(vs.vendors);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load analytics");
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleRunBenchmark() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/api/reconciliation/evaluate", {
        method: "POST",
        body: JSON.stringify({ name: "Ground-Truth Synthetic Benchmark", seed: 42, num_transactions: 40 }),
      });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Benchmark run failed");
    } finally {
      setBusy(false);
    }
  }

  const live = reconAnalytics?.live_operational;
  const offline = reconAnalytics?.offline_evaluation;
  const bench = offline?.latest_benchmark?.metrics as Record<string, number | string | boolean> | undefined;

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#202722]">
              Finance Intelligence & Reconciliation Analytics
            </h1>
            <p className="text-xs text-[#737B75] mt-0.5">
              Strict separation between live operational reconciliation metrics and offline ground-truth benchmarks.
            </p>
          </div>
          <Button onClick={() => void handleRunBenchmark()} disabled={busy} className="text-xs">
            <Play className="h-3.5 w-3.5" />
            {busy ? "Running Benchmark..." : "Run Synthetic Benchmark (seed=42)"}
          </Button>
        </div>

        {error && (
          <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3.5 text-xs text-[#B91C1C]">{error}</div>
        )}

        {!reconAnalytics && !error && <Skeleton className="h-64" />}

        {reconAnalytics && (
          <>
            {/* Section 1: Live Operational Metrics */}
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-[#166534]" />
                <h2 className="text-sm font-semibold text-[#202722]">Live Operational Metrics</h2>
                <Badge tone="success">Production Telemetry</Badge>
              </div>

              {live?.latest_run ? (
                <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-5">
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">CANONICAL VALUE</div>
                      <div className="text-lg font-semibold text-[#202722] mt-1 tabular-nums">
                        {formatCurrency(live.latest_run.total_canonical_value, "USD")}
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">EXACT / FUZZY / AI</div>
                      <div className="text-lg font-semibold text-[#166534] mt-1 tabular-nums">
                        {live.latest_run.exact_matches} / {live.latest_run.fuzzy_matches} / {live.latest_run.ai_matches}
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">SUPERSEDED / EXCEPTIONS</div>
                      <div className="text-lg font-semibold text-[#B45309] mt-1 tabular-nums">
                        {live.latest_run.superseded_count} / {live.latest_run.exceptions_count}
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">PROCESSING LATENCY</div>
                      <div className="text-lg font-semibold text-[#202722] mt-1 tabular-nums">
                        {live.latest_run.processing_time_ms.toFixed(1)} ms
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">ESTIMATED AI COST</div>
                      <div className="text-lg font-semibold text-[#202722] mt-1 tabular-nums">
                        ${live.latest_run.ai_estimated_cost_usd.toFixed(5)}
                      </div>
                    </CardContent>
                  </Card>
                </div>
              ) : (
                <Card>
                  <CardContent className="p-5 text-xs text-[#737B75]">
                    No live reconciliation runs recorded yet.
                  </CardContent>
                </Card>
              )}
            </div>

            {/* Section 2: Offline Ground-Truth Evaluation Metrics */}
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <FlaskConical className="h-4 w-4 text-[#1D4ED8]" />
                <h2 className="text-sm font-semibold text-[#202722]">Offline Ground-Truth Evaluation</h2>
                <Badge tone="info">Synthetic Benchmark</Badge>
              </div>

              {bench ? (
                <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">PRECISION / RECALL / F1</div>
                      <div className="text-lg font-semibold text-[#202722] mt-1 tabular-nums">
                        {((Number(bench.precision) || 0) * 100).toFixed(1)}% ·{" "}
                        {((Number(bench.recall) || 0) * 100).toFixed(1)}% ·{" "}
                        {((Number(bench.f1_score) || 0) * 100).toFixed(1)}%
                      </div>
                      <div className="text-[11px] text-[#737B75]">
                        Candidate Recall: {((Number(bench.raw_candidate_recall) || 0) * 100).toFixed(1)}%
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">STAGE COVERAGE</div>
                      <div className="text-lg font-semibold text-[#166534] mt-1 tabular-nums">
                        Exact: {((Number(bench.exact_match_coverage) || 0) * 100).toFixed(1)}%
                      </div>
                      <div className="text-[11px] text-[#737B75]">
                        AI Acceptance Rate: {((Number(bench.ai_acceptance_rate) || 0) * 100).toFixed(1)}%
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">FINANCIAL SAFETY</div>
                      <div className="text-lg font-semibold text-[#202722] mt-1 tabular-nums flex items-center gap-1.5">
                        <ShieldCheck className="h-4 w-4 text-[#166534]" />
                        {Number(bench.silent_drop_count) || 0} silent drops
                      </div>
                      <div className="text-[11px] text-[#737B75]">
                        Dup Escape: {((Number(bench.duplicate_escape_rate) || 0) * 100).toFixed(2)}% · Critical:{" "}
                        {((Number(bench.critical_error_rate) || 0) * 100).toFixed(2)}%
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="text-[11px] text-[#737B75]">INCORRECTLY MATCHED VALUE</div>
                      <div className="text-lg font-semibold text-[#B91C1C] mt-1 tabular-nums">
                        {formatCurrency(Number(bench.incorrectly_matched_value) || 0, "USD")}
                      </div>
                      <div className="text-[11px] text-[#737B75]">
                        Canonical: {formatCurrency(Number(bench.total_canonical_value) || 0, "USD")}
                      </div>
                    </CardContent>
                  </Card>
                </div>
              ) : (
                <Card>
                  <CardContent className="p-5 text-xs text-[#737B75]">
                    No ground-truth evaluation benchmark run yet. Click &quot;Run Synthetic Benchmark&quot; above to compute Precision, Recall, F1, and Financial Safety metrics.
                  </CardContent>
                </Card>
              )}
            </div>

            {/* Vendor Spend Chart */}
            <Card>
              <CardHeader>
                <CardTitle>Vendor Spend Breakdown (Invoiced vs Paid vs Outstanding)</CardTitle>
              </CardHeader>
              <CardContent className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={vendorSpend.slice(0, 8)}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EAECE6" vertical={false} />
                    <XAxis dataKey="vendor_name" tick={{ fill: "#737B75", fontSize: 11 }} interval={0} angle={-15} textAnchor="end" height={55} />
                    <YAxis tick={{ fill: "#737B75", fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#FFFFFF", borderColor: "#E5E7E2", borderRadius: "8px", fontSize: "12px" }} />
                    <Legend />
                    <Bar dataKey="invoiced" name="Invoiced" fill="#166534" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="paid" name="Paid" fill="#059669" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="outstanding" name="Outstanding" fill="#D97706" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </AppShell>
  );
}
