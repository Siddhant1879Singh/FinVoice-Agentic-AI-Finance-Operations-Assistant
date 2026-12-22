"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, Search, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";
import type { InvoiceListItem, PaginatedInvoicesResponse } from "@/types";

export default function InvoicesPage() {
  const [invoices, setInvoices] = useState<InvoiceListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);

  const loadInvoices = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "15" });
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      const res = await apiFetch<PaginatedInvoicesResponse>(`/api/invoices?${params.toString()}`);
      setInvoices(res.items);
      setTotal(res.meta.total);
    } finally {
      setLoading(false);
    }
  }, [page, search, statusFilter]);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams({ page: String(page), page_size: "15" });
    if (search.trim()) params.set("search", search.trim());
    if (statusFilter) params.set("status", statusFilter);
    apiFetch<PaginatedInvoicesResponse>(`/api/invoices?${params.toString()}`)
      .then((res) => {
        if (active) {
          setInvoices(res.items);
          setTotal(res.meta.total);
          setLoading(false);
        }
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page, search, statusFilter]);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setBanner(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await apiFetch<{ invoice_number?: string; reconciliation?: { match_status?: string } }>(
        "/api/invoices/upload",
        {
          method: "POST",
          body: formData,
        }
      );
      setBanner(
        `Processed ${res.invoice_number || file.name} — Reconciliation: ${res.reconciliation?.match_status || "completed"}`
      );
      await loadInvoices();
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Invoices &amp; Three-Way Reconciliation</h1>
            <p className="text-xs text-[#737B75] mt-0.5">
              Search invoices, upload PDF/image bills for OCR extraction, and run deterministic PO/GRN matching.
            </p>
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#166534] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#14532D] transition-colors shadow-xs">
            <Upload className="h-3.5 w-3.5" />
            {uploading ? "Extracting OCR..." : "Upload Invoice (PDF/Image)"}
            <input type="file" accept=".pdf,.png,.jpg,.jpeg" className="hidden" onChange={handleFileUpload} disabled={uploading} />
          </label>
        </div>

        {banner && (
          <div className="rounded-xl border border-[#BBF7D0] bg-[#ECFDF5] px-4 py-3 text-xs text-[#166534]">
            {banner}
          </div>
        )}

        <Card>
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
            <CardTitle>Invoice Ledger ({total})</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative w-64">
                <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-[#737B75]" />
                <Input
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Invoice #, vendor, or PO..."
                  className="pl-8 text-xs"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                className="rounded-lg border border-[#D7DBD3] bg-white px-3 py-2 text-xs text-[#202722]"
              >
                <option value="">All Statuses</option>
                <option value="pending">Pending</option>
                <option value="overdue">Overdue</option>
                <option value="partially_paid">Partially Paid</option>
                <option value="paid">Paid</option>
              </select>
              <Button variant="outline" onClick={() => void loadInvoices()} className="py-1.5">
                <RefreshCw className="h-3.5 w-3.5" />
              </Button>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-y border-[#E5E7E2] bg-[#FAFAF7] text-[11px] font-semibold uppercase text-[#737B75]">
                  <tr>
                    <th className="py-3 px-4">Invoice #</th>
                    <th className="py-3 pr-4">Vendor</th>
                    <th className="py-3 pr-4">Due Date</th>
                    <th className="py-3 pr-4 text-right">Total</th>
                    <th className="py-3 pr-4 text-right">Outstanding</th>
                    <th className="py-3 pr-4">Status</th>
                    <th className="py-3 pr-4">3-Way Match</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E7E2]">
                  {loading && (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-[#737B75]">
                        Loading invoices...
                      </td>
                    </tr>
                  )}
                  {!loading &&
                    invoices.map((inv) => (
                      <tr key={inv.id} className="hover:bg-[#FAFAF7]">
                        <td className="py-3 px-4 font-mono font-medium text-[#166534]">
                          <Link href={`/invoices/${inv.id}`} className="hover:underline">
                            {inv.invoice_number}
                          </Link>
                        </td>
                        <td className="py-3 pr-4 text-[#202722] font-medium">{inv.vendor_name}</td>
                        <td className="py-3 pr-4 text-[#737B75]">
                          {formatDate(inv.due_date)}
                          {inv.days_overdue > 0 && (
                            <span className="ml-2 text-[11px] font-medium text-[#B91C1C]">({inv.days_overdue}d overdue)</span>
                          )}
                        </td>
                        <td className="py-3 pr-4 text-right font-mono text-[#4A534C] tabular-nums">
                          {formatCurrency(inv.total_amount, inv.currency)}
                        </td>
                        <td className="py-3 pr-4 text-right font-mono font-semibold text-[#202722] tabular-nums">
                          {formatCurrency(inv.outstanding_amount, inv.currency)}
                        </td>
                        <td className="py-3 pr-4">
                          <Badge tone={statusTone(inv.status)}>{inv.status}</Badge>
                        </td>
                        <td className="py-3 pr-4">
                          <Badge tone={statusTone(inv.reconciliation_status)}>{inv.reconciliation_status}</Badge>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>

            <div className="px-4 py-3 border-t border-[#E5E7E2] flex items-center justify-between text-xs text-[#737B75]">
              <span>
                Page {page} of {Math.max(1, Math.ceil(total / 15))}
              </span>
              <div className="flex gap-2">
                <Button variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                  Previous
                </Button>
                <Button variant="outline" disabled={page * 15 >= total} onClick={() => setPage((p) => p + 1)}>
                  Next
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
