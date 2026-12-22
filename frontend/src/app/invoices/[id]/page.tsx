"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, CheckCircle2, CreditCard, GitCompare } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";
import type { InvoiceDetailResponse } from "@/types";

function InvoiceDetailContent() {
  const params = useParams<{ id: string }>();
  const [invoice, setInvoice] = useState<InvoiceDetailResponse | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const invoiceId = params?.id;

  const loadDetail = useCallback(async () => {
    if (!invoiceId) return;
    const data = await apiFetch<InvoiceDetailResponse>(`/api/invoices/${invoiceId}`);
    setInvoice(data);
  }, [invoiceId]);

  useEffect(() => {
    if (!invoiceId) return;
    let active = true;
    apiFetch<InvoiceDetailResponse>(`/api/invoices/${invoiceId}`).then((data) => {
      if (active) setInvoice(data);
    });
    return () => {
      active = false;
    };
  }, [invoiceId]);

  async function handleReconcile() {
    if (!invoice) return;
    setBusy(true);
    setFeedback(null);
    try {
      const res = await apiFetch<{ match_status: string; summary: string }>(
        `/api/invoices/${invoice.id}/reconcile`,
        { method: "POST" }
      );
      setFeedback(`Reconciliation completed: ${res.match_status} — ${res.summary}`);
      await loadDetail();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Reconciliation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleRequestPayment() {
    if (!invoice) return;
    setBusy(true);
    setFeedback(null);
    try {
      const res = await apiFetch<{ approval_id?: string; message?: string }>(
        `/api/payments/${invoice.id}/request-approval`,
        {
          method: "POST",
          body: JSON.stringify({ amount: invoice.outstanding_amount }),
        }
      );
      setFeedback(res.message || `Payment approval requested (${res.approval_id})`);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Payment approval request failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <Link href="/invoices" className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white">
          <ArrowLeft className="h-4 w-4" />
          Back to Invoices
        </Link>

        {!invoice ? (
          <div className="text-sm text-slate-400">Loading invoice details...</div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-3">
                  <h1 className="text-2xl font-bold font-mono text-white">{invoice.invoice_number}</h1>
                  <Badge tone={statusTone(invoice.status)}>{invoice.status}</Badge>
                  <Badge tone={statusTone(invoice.reconciliation_status)}>{invoice.reconciliation_status}</Badge>
                </div>
                <p className="text-sm text-slate-400 mt-1">
                  Vendor: {invoice.vendor_name} • PO: {invoice.po_number || "None"} • Due: {formatDate(invoice.due_date)}
                </p>
              </div>
              <div className="flex gap-2">
                <Button variant="outline" onClick={() => void handleReconcile()} disabled={busy}>
                  <GitCompare className="h-4 w-4" />
                  Run 3-Way Match
                </Button>
                {Number(invoice.outstanding_amount) > 0 && (
                  <Button variant="primary" onClick={() => void handleRequestPayment()} disabled={busy}>
                    <CreditCard className="h-4 w-4" />
                    Request Payment Approval
                  </Button>
                )}
              </div>
            </div>

            {feedback && (
              <div className="flex items-center gap-2 rounded-lg border border-blue-800/70 bg-blue-950/40 px-4 py-3 text-sm text-blue-200">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                {feedback}
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-4">
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs text-slate-400">Total Amount</div>
                  <div className="mt-1 text-lg font-bold font-mono text-white">
                    {formatCurrency(invoice.total_amount, invoice.currency)}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs text-slate-400">Tax Amount</div>
                  <div className="mt-1 text-lg font-bold font-mono text-slate-200">
                    {formatCurrency(invoice.tax_amount, invoice.currency)}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs text-slate-400">Paid</div>
                  <div className="mt-1 text-lg font-bold font-mono text-emerald-400">
                    {formatCurrency(invoice.paid_amount, invoice.currency)}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs text-slate-400">Outstanding</div>
                  <div className="mt-1 text-lg font-bold font-mono text-amber-400">
                    {formatCurrency(invoice.outstanding_amount, invoice.currency)}
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* Line Items */}
            <Card>
              <CardHeader>
                <CardTitle>Line Items</CardTitle>
              </CardHeader>
              <CardContent>
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                    <tr>
                      <th className="py-2 pr-4">Description</th>
                      <th className="py-2 pr-4 text-right">Qty</th>
                      <th className="py-2 pr-4 text-right">Unit Price</th>
                      <th className="py-2 pr-4 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {invoice.line_items.map((li) => (
                      <tr key={li.id}>
                        <td className="py-2.5 pr-4 text-slate-200">{li.description}</td>
                        <td className="py-2.5 pr-4 text-right font-mono">{li.quantity}</td>
                        <td className="py-2.5 pr-4 text-right font-mono">
                          {formatCurrency(li.unit_price, invoice.currency)}
                        </td>
                        <td className="py-2.5 pr-4 text-right font-mono text-white">
                          {formatCurrency(li.total, invoice.currency)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>

            {/* Reconciliations */}
            {invoice.reconciliations.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle>Reconciliation History</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  {invoice.reconciliations.map((r) => (
                    <div key={r.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1">
                      <div className="flex items-center justify-between">
                        <Badge tone={statusTone(r.match_status)}>{r.match_status}</Badge>
                        <span className="text-xs text-slate-500">{formatDate(r.created_at)}</span>
                      </div>
                      <p className="text-sm text-slate-300">{r.summary}</p>
                    </div>
                  ))}
                </CardContent>
              </Card>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

export default function InvoiceDetailPage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-slate-400">Loading invoice...</div>}>
      <InvoiceDetailContent />
    </Suspense>
  );
}
