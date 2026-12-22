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
        <Link href="/invoices" className="inline-flex items-center gap-1.5 text-xs font-medium text-[#737B75] hover:text-[#202722]">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Invoices
        </Link>

        {!invoice ? (
          <div className="text-xs text-[#737B75]">Loading invoice details...</div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-3">
                  <h1 className="text-xl font-semibold font-mono text-[#202722]">{invoice.invoice_number}</h1>
                  <Badge tone={statusTone(invoice.status)}>{invoice.status}</Badge>
                  <Badge tone={statusTone(invoice.reconciliation_status)}>{invoice.reconciliation_status}</Badge>
                </div>
                <p className="text-xs text-[#737B75] mt-1">
                  Vendor: {invoice.vendor_name} • PO: {invoice.po_number || "None"} • Due: {formatDate(invoice.due_date)}
                </p>
              </div>
              <div className="flex gap-2">
                <Button variant="outline" onClick={() => void handleReconcile()} disabled={busy} className="text-xs">
                  <GitCompare className="h-3.5 w-3.5" />
                  Run 3-Way Match
                </Button>
                {Number(invoice.outstanding_amount) > 0 && (
                  <Button variant="primary" onClick={() => void handleRequestPayment()} disabled={busy} className="text-xs">
                    <CreditCard className="h-3.5 w-3.5" />
                    Request Payment Approval
                  </Button>
                )}
              </div>
            </div>

            {feedback && (
              <div className="flex items-center gap-2 rounded-xl border border-[#BBF7D0] bg-[#ECFDF5] px-4 py-3 text-xs text-[#166534]">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                {feedback}
              </div>
            )}

            <div className="grid gap-3.5 sm:grid-cols-4">
              <Card>
                <CardContent className="p-4">
                  <div className="text-[11px] font-medium text-[#737B75]">TOTAL AMOUNT</div>
                  <div className="mt-1 text-lg font-semibold font-mono text-[#202722] tabular-nums">
                    {formatCurrency(invoice.total_amount, invoice.currency)}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-[11px] font-medium text-[#737B75]">TAX AMOUNT</div>
                  <div className="mt-1 text-lg font-semibold font-mono text-[#4A534C] tabular-nums">
                    {formatCurrency(invoice.tax_amount, invoice.currency)}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-[11px] font-medium text-[#737B75]">PAID</div>
                  <div className="mt-1 text-lg font-semibold font-mono text-[#166534] tabular-nums">
                    {formatCurrency(invoice.paid_amount, invoice.currency)}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-[11px] font-medium text-[#737B75]">OUTSTANDING</div>
                  <div className="mt-1 text-lg font-semibold font-mono text-[#B45309] tabular-nums">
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
              <CardContent className="p-0 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-y border-[#E5E7E2] bg-[#FAFAF7] text-[11px] font-semibold uppercase text-[#737B75]">
                    <tr>
                      <th className="py-2.5 px-4">Description</th>
                      <th className="py-2.5 pr-4 text-right">Qty</th>
                      <th className="py-2.5 pr-4 text-right">Unit Price</th>
                      <th className="py-2.5 px-4 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5E7E2]">
                    {invoice.line_items.map((li) => (
                      <tr key={li.id}>
                        <td className="py-2.5 px-4 text-[#202722]">{li.description}</td>
                        <td className="py-2.5 pr-4 text-right font-mono">{li.quantity}</td>
                        <td className="py-2.5 pr-4 text-right font-mono">
                          {formatCurrency(li.unit_price, invoice.currency)}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono font-semibold text-[#202722]">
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
                <CardContent className="space-y-2.5">
                  {invoice.reconciliations.map((r) => (
                    <div key={r.id} className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3 space-y-1">
                      <div className="flex items-center justify-between">
                        <Badge tone={statusTone(r.match_status)}>{r.match_status}</Badge>
                        <span className="text-[11px] text-[#737B75]">{formatDate(r.created_at)}</span>
                      </div>
                      <p className="text-xs text-[#4A534C]">{r.summary}</p>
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
    <Suspense fallback={<div className="p-6 text-xs text-[#737B75]">Loading invoice...</div>}>
      <InvoiceDetailContent />
    </Suspense>
  );
}
