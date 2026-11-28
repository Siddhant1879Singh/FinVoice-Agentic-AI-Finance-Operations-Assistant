"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckSquare,
  FileText,
  IndianRupee,
} from "lucide-react";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";
import type { OverviewAnalytics } from "@/types";

const PIE_COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"];

export default function DashboardPage() {
  const [data, setData] = useState<OverviewAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<OverviewAnalytics>("/api/analytics/overview")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load overview"));
  }, []);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">Financial Operations Overview</h1>
            <p className="text-sm text-slate-400">
              Real-time deterministic ledger metrics, vendor exposure, and agentic workflow controls.
            </p>
          </div>
          <Link
            href="/assistant"
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 transition-colors"
          >
            <Bot className="h-4 w-4" />
            Ask FinVoice AI
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-800/70 bg-rose-950/50 p-4 text-sm text-rose-300">{error}</div>
        )}

        {!data && !error && <div className="text-sm text-slate-400">Loading financial metrics...</div>}

        {data && (
          <>
            {/* KPI Cards */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between text-slate-400">
                    <span className="text-xs font-medium uppercase tracking-wider">Outstanding (INR)</span>
                    <IndianRupee className="h-4 w-4 text-blue-400" />
                  </div>
                  <div className="mt-2 text-2xl font-bold text-white">
                    {formatCurrency(data.outstanding_by_currency.INR || "0", "INR")}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    USD: {formatCurrency(data.outstanding_by_currency.USD || "0", "USD")}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between text-slate-400">
                    <span className="text-xs font-medium uppercase tracking-wider">Overdue (INR)</span>
                    <AlertTriangle className="h-4 w-4 text-rose-400" />
                  </div>
                  <div className="mt-2 text-2xl font-bold text-rose-400">
                    {formatCurrency(data.overdue_by_currency.INR || "0", "INR")}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    USD: {formatCurrency(data.overdue_by_currency.USD || "0", "USD")}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between text-slate-400">
                    <span className="text-xs font-medium uppercase tracking-wider">Total Invoices</span>
                    <FileText className="h-4 w-4 text-emerald-400" />
                  </div>
                  <div className="mt-2 text-2xl font-bold text-white">{data.total_invoices}</div>
                  <div className="mt-1 text-xs text-slate-400">Tracked across 22+ vendors</div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between text-slate-400">
                    <span className="text-xs font-medium uppercase tracking-wider">Pending Approvals</span>
                    <CheckSquare className="h-4 w-4 text-amber-400" />
                  </div>
                  <div className="mt-2 text-2xl font-bold text-amber-400">{data.pending_approvals}</div>
                  <Link href="/approvals" className="mt-1 inline-block text-xs text-blue-400 hover:underline">
                    Review approval queue →
                  </Link>
                </CardContent>
              </Card>
            </div>

            {/* Charts */}
            <div className="grid gap-6 lg:grid-cols-3">
              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle>Top Vendor Outstanding Exposure</CardTitle>
                </CardHeader>
                <CardContent className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.outstanding_by_vendor}>
                      <XAxis dataKey="vendor_name" tick={{ fill: "#94a3b8", fontSize: 11 }} interval={0} angle={-15} textAnchor="end" height={55} />
                      <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", color: "#f8fafc" }}
                      />
                      <Bar dataKey="outstanding" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Invoice Status Distribution</CardTitle>
                </CardHeader>
                <CardContent className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={data.status_distribution}
                        dataKey="count"
                        nameKey="status"
                        cx="50%"
                        cy="50%"
                        innerRadius={50}
                        outerRadius={85}
                        paddingAngle={3}
                      >
                        {data.status_distribution.map((entry, idx) => (
                          <Cell key={entry.status} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip
                        contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", color: "#f8fafc" }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            </div>

            {/* Recent Audit Activity */}
            <Card>
              <CardHeader>
                <CardTitle>Recent Audit & Operation Trail</CardTitle>
              </CardHeader>
              <CardContent>
                {data.recent_activity.length === 0 ? (
                  <p className="text-sm text-slate-500">No audit events recorded yet.</p>
                ) : (
                  <div className="divide-y divide-slate-800/80">
                    {data.recent_activity.map((item) => (
                      <div key={item.id} className="flex items-center justify-between py-2.5 text-sm">
                        <div className="flex items-center gap-3">
                          <Badge tone="info">{item.action}</Badge>
                          <span className="text-slate-300">
                            {item.resource_type} <span className="font-mono text-xs text-slate-400">{item.resource_id}</span>
                          </span>
                        </div>
                        <span className="text-xs text-slate-500">{formatDate(item.timestamp)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </AppShell>
  );
}
