"use client";

import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";

interface PaymentTrends {
  series: Array<{ month: string; INR: number; USD: number }>;
  total_payments: number;
}

interface InvoiceAnalytics {
  total_invoices: number;
  aging_buckets: Array<{ bucket: string; count: number }>;
  reconciliation_breakdown: Array<{ status: string; count: number }>;
}

export default function AnalyticsPage() {
  const [payments, setPayments] = useState<PaymentTrends | null>(null);
  const [invoices, setInvoices] = useState<InvoiceAnalytics | null>(null);

  useEffect(() => {
    void Promise.all([
      apiFetch<PaymentTrends>("/api/analytics/payments").then(setPayments),
      apiFetch<InvoiceAnalytics>("/api/analytics/invoices").then(setInvoices),
    ]);
  }, []);

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Financial Analytics</h1>
          <p className="text-sm text-slate-400">
            Payment velocity, invoice aging buckets, and three-way reconciliation coverage.
          </p>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Monthly Payment Trends (INR vs USD)</CardTitle>
            </CardHeader>
            <CardContent className="h-80">
              {payments ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={payments.series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="month" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b" }} />
                    <Line type="monotone" dataKey="INR" stroke="#3b82f6" strokeWidth={2} />
                    <Line type="monotone" dataKey="USD" stroke="#10b981" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <div className="text-sm text-slate-500">Loading payment trends...</div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Invoice Aging Buckets</CardTitle>
            </CardHeader>
            <CardContent className="h-80">
              {invoices ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={invoices.aging_buckets}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="bucket" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b" }} />
                    <Bar dataKey="count" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="text-sm text-slate-500">Loading invoice aging...</div>
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Reconciliation Status Breakdown</CardTitle>
            </CardHeader>
            <CardContent className="h-72">
              {invoices ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={invoices.reconciliation_breakdown}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="status" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b" }} />
                    <Bar dataKey="count" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : null}
            </CardContent>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
