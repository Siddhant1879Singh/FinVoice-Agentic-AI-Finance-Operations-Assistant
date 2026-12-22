"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertOctagon,
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock,
  GitCompareArrows,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Skeleton, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";
import type { OverviewAnalytics } from "@/types";

const STAGE_COLORS = ["#166534", "#059669", "#2563EB", "#D97706", "#B91C1C"];

export default function DashboardPage() {
  const [data, setData] = useState<OverviewAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dateRange, setDateRange] = useState<"all" | "30d" | "90d">("all");

  useEffect(() => {
    let active = true;
    apiFetch<OverviewAnalytics>("/api/analytics/overview")
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load overview");
      });
    return () => {
      active = false;
    };
  }, []);

  const recon = data?.reconciliation;

  return (
    <AppShell>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#202722]">
              Finance Operations Overview
            </h1>
            <p className="text-xs text-[#737B75] mt-0.5">
              Canonical ledger accounting, multi-source reconciliation, and autonomous financial controls.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="inline-flex rounded-lg border border-[#E5E7E2] bg-white p-0.5 text-xs">
              {(["all", "30d", "90d"] as const).map((r) => (
                <button
                  key={r}
                  onClick={() => setDateRange(r)}
                  className={`rounded-md px-2.5 py-1 font-medium cursor-pointer transition-colors ${
                    dateRange === r ? "bg-[#166534] text-white" : "text-[#737B75] hover:text-[#202722]"
                  }`}
                >
                  {r === "all" ? "All Time" : r === "30d" ? "30 Days" : "90 Days"}
                </button>
              ))}
            </div>
            <Link href="/reconciliation">
              <Button variant="outline" className="text-xs py-1.5">
                <GitCompareArrows className="h-3.5 w-3.5" />
                Reconcile Sources
              </Button>
            </Link>
            <Link href="/assistant">
              <Button className="text-xs py-1.5">
                <Bot className="h-3.5 w-3.5" />
                Ask FinVoice AI
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-xs text-[#B91C1C]">
            {error}
          </div>
        )}

        {!data && !error && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </div>
        )}

        {data && (
          <>
            {/* Compact KPI Strip */}
            <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardContent className="p-4">
                  <div className="flex items-center justify-between text-[11px] font-medium text-[#737B75]">
                    <span>CANONICAL VALUE</span>
                    <CheckCircle2 className="h-3.5 w-3.5 text-[#166534]" />
                  </div>
                  <div className="mt-1.5 text-xl font-semibold text-[#202722] tabular-nums">
                    {recon?.has_run
                      ? formatCurrency(recon.total_canonical_value, "USD")
                      : formatCurrency(data.outstanding_by_currency.INR || "0", "INR")}
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-[#737B75]">
                    <span>
                      Unresolved:{" "}
                      <strong className="text-[#B45309]">
                        {recon?.has_run ? formatCurrency(recon.unresolved_canonical_value, "USD") : "—"}
                      </strong>
                    </span>
                    {recon?.has_run && (
                      <Badge tone="success" className="text-[10px]">
                        {recon.reconciliation_success_rate}% matched
                      </Badge>
                    )}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-4">
                  <div className="flex items-center justify-between text-[11px] font-medium text-[#737B75]">
                    <span>SOURCE RECORDS</span>
                    <GitCompareArrows className="h-3.5 w-3.5 text-[#166534]" />
                  </div>
                  <div className="mt-1.5 text-xl font-semibold text-[#202722] tabular-nums">
                    {data.total_invoices} <span className="text-xs font-normal text-[#737B75]">invoices</span>
                  </div>
                  <div className="mt-1 text-[11px] text-[#737B75]">
                    Ledger: {recon?.ledger_records ?? 0} · Bank: {recon?.bank_transactions ?? 0} · Inv:{" "}
                    {recon?.invoice_records ?? data.total_invoices}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-4">
                  <div className="flex items-center justify-between text-[11px] font-medium text-[#737B75]">
                    <span>RECONCILED / UNMATCHED</span>
                    <Clock className="h-3.5 w-3.5 text-[#737B75]" />
                  </div>
                  <div className="mt-1.5 text-xl font-semibold text-[#202722] tabular-nums">
                    {recon?.reconciled_transactions ?? 0}{" "}
                    <span className="text-xs font-normal text-[#737B75]">
                      / {recon?.unmatched_transactions ?? 0} unmatched
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-[#737B75]">
                    Run latency: {recon?.processing_time_ms ? `${recon.processing_time_ms.toFixed(1)} ms` : "Not run yet"}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-4">
                  <div className="flex items-center justify-between text-[11px] font-medium text-[#737B75]">
                    <span>CONTROL QUEUE</span>
                    <AlertOctagon className="h-3.5 w-3.5 text-[#B91C1C]" />
                  </div>
                  <div className="mt-1.5 text-xl font-semibold text-[#202722] tabular-nums">
                    {recon?.pending_exceptions ?? 0}{" "}
                    <span className="text-xs font-normal text-[#737B75]">exceptions</span>
                  </div>
                  <div className="mt-1 flex items-center gap-3 text-[11px]">
                    <Link href="/exceptions" className="text-[#166534] font-medium hover:underline">
                      Exceptions →
                    </Link>
                    <Link href="/approvals" className="text-[#B45309] font-medium hover:underline">
                      {data.pending_approvals} Approvals →
                    </Link>
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* AI Grounded Insight Banner */}
            <Card className="border-[#BBF7D0] bg-[#F7FBF8]">
              <CardContent className="p-4 flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-start gap-3">
                  <div className="rounded-lg bg-[#166534]/10 p-2 text-[#166534] mt-0.5">
                    <Sparkles className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-[#202722]">
                      Autonomous Finance Intelligence Summary
                    </div>
                    <p className="text-xs text-[#4A534C] mt-0.5">
                      {recon?.has_run
                        ? `Latest run "${recon.latest_run_name}" reconciled ${recon.reconciled_transactions} canonical transactions (${recon.reconciliation_success_rate}% coverage) via ${recon.ai_stats.provider_mode} mode (${recon.ai_stats.ai_matches} AI-verified). ${recon.pending_exceptions} open exceptions await review.`
                        : `Tracking ${data.total_invoices} invoices with ${formatCurrency(data.overdue_by_currency.INR || "0", "INR")} INR overdue exposure and ${data.pending_approvals} pending approvals. Run Multi-Source Reconciliation to populate canonical ledger metrics.`}
                    </p>
                  </div>
                </div>
                <Link href="/reconciliation">
                  <Button variant="outline" className="text-xs py-1.5 bg-white">
                    Open Reconciliation
                  </Button>
                </Link>
              </CardContent>
            </Card>

            {/* Charts Grid */}
            <div className="grid gap-5 lg:grid-cols-3">
              <Card className="lg:col-span-2">
                <CardHeader className="flex flex-row items-center justify-between">
                  <div>
                    <CardTitle>Top Vendor Outstanding Exposure</CardTitle>
                    <p className="text-[11px] text-[#737B75]">Deterministic payable balances across active vendors</p>
                  </div>
                  <Link href="/vendors" className="text-xs font-medium text-[#166534] hover:underline">
                    View all →
                  </Link>
                </CardHeader>
                <CardContent className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.outstanding_by_vendor}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#EAECE6" vertical={false} />
                      <XAxis
                        dataKey="vendor_name"
                        tick={{ fill: "#737B75", fontSize: 11 }}
                        interval={0}
                        angle={-15}
                        textAnchor="end"
                        height={55}
                      />
                      <YAxis tick={{ fill: "#737B75", fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#FFFFFF",
                          borderColor: "#E5E7E2",
                          borderRadius: "8px",
                          color: "#202722",
                          fontSize: "12px",
                        }}
                      />
                      <Bar dataKey="outstanding" fill="#166534" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>
                    {recon?.has_run ? "Match Stage Distribution" : "Invoice Status Distribution"}
                  </CardTitle>
                  <p className="text-[11px] text-[#737B75]">
                    {recon?.has_run ? "Exact, Fuzzy, AI & Exception outcomes" : "Current invoice lifecycle breakdown"}
                  </p>
                </CardHeader>
                <CardContent className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={
                          recon?.has_run && recon.match_stage_distribution.some((d) => d.count > 0)
                            ? recon.match_stage_distribution.filter((d) => d.count > 0)
                            : data.status_distribution
                        }
                        dataKey="count"
                        nameKey={recon?.has_run ? "stage" : "status"}
                        cx="50%"
                        cy="46%"
                        innerRadius={48}
                        outerRadius={76}
                        paddingAngle={3}
                      >
                        {(recon?.has_run ? recon.match_stage_distribution : data.status_distribution).map(
                          (_entry, idx) => (
                            <Cell key={idx} fill={STAGE_COLORS[idx % STAGE_COLORS.length]} />
                          )
                        )}
                      </Pie>
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#FFFFFF",
                          borderColor: "#E5E7E2",
                          borderRadius: "8px",
                          fontSize: "12px",
                        }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            </div>

            {/* Bottom Row: Exception Breakdown + Recent Activity */}
            <div className="grid gap-5 lg:grid-cols-3">
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle>Exception Breakdown</CardTitle>
                  <Link href="/exceptions" className="text-xs font-medium text-[#166534] hover:underline">
                    Manage →
                  </Link>
                </CardHeader>
                <CardContent>
                  {recon?.exception_breakdown && recon.exception_breakdown.length > 0 ? (
                    <div className="space-y-2.5">
                      {recon.exception_breakdown.map((ex) => (
                        <div
                          key={ex.reason}
                          className="flex items-center justify-between rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] px-3 py-2 text-xs"
                        >
                          <Badge tone={statusTone(ex.reason)}>{ex.reason}</Badge>
                          <span className="font-semibold text-[#202722] tabular-nums">{ex.count}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-[#737B75] py-6 text-center">
                      No reconciliation exceptions recorded in the latest run.
                    </p>
                  )}
                </CardContent>
              </Card>

              <Card className="lg:col-span-2">
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle>Recent Finance & Audit Activity</CardTitle>
                  <Link href="/audit-logs" className="text-xs font-medium text-[#166534] hover:underline">
                    Full Audit Trail →
                  </Link>
                </CardHeader>
                <CardContent>
                  <div className="divide-y divide-[#E5E7E2]">
                    {data.recent_activity.slice(0, 6).map((act) => (
                      <div key={act.id} className="flex items-center justify-between py-2.5 text-xs">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <Badge tone="default" className="font-mono text-[10px] shrink-0">
                            {act.resource_type}
                          </Badge>
                          <span className="font-medium text-[#202722] truncate">{act.action}</span>
                          <span className="text-[#737B75] font-mono text-[11px] truncate">
                            {act.resource_id.slice(0, 12)}
                          </span>
                        </div>
                        <span className="text-[11px] text-[#737B75] shrink-0 ml-3">
                          {formatDate(act.timestamp)}
                        </span>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
