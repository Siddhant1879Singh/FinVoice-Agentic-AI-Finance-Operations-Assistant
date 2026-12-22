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
            <h1 className="text-2xl font-bold text-white">Invoices & Three-Way Reconciliation</h1>
            <p className="text-sm text-slate-400">
              Search invoices, upload PDF/image bills for OCR extraction, and run deterministic PO/GRN matching.
            </p>
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 transition-colors">
            <Upload className="h-4 w-4" />
            {uploading ? "Extracting OCR..." : "Upload Invoice (PDF/Image)"}
            <input type="file" accept=".pdf,.png,.jpg,.jpeg" className="hidden" onChange={handleFileUpload} disabled={uploading} />
          </label>
        </div>

        {banner && (
          <div className="rounded-lg border border-blue-800/70 bg-blue-950/40 px-4 py-3 text-sm text-blue-200">
            {banner}
          </div>
        )}

        <Card>
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
            <CardTitle>Invoice Ledger ({total})</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative w-64">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <Input
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Invoice #, vendor, or PO..."
                  className="pl-9"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-200"
              >
                <option value="">All Statuses</option>
                <option value="pending">Pending</option>
                <option value="overdue">Overdue</option>
                <option value="partially_paid">Partially Paid</option>
                <option value="paid">Paid</option>
              </select>
              <Button variant="outline" onClick={() => void loadInvoices()}>
                <RefreshCw className="h-4 w-4" />
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="py-3 pr-4">Invoice #</th>
                    <th className="py-3 pr-4">Vendor</th>
                    <th className="py-3 pr-4">Due Date</th>
                    <th className="py-3 pr-4 text-right">Total</th>
                    <th className="py-3 pr-4 text-right">Outstanding</th>
                    <th className="py-3 pr-4">Status</th>
                    <th className="py-3 pr-4">3-Way Match</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {loading && (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-slate-500">
                        Loading invoices...
                      </td>
                    </tr>
                  )}
                  {!loading &&
                    invoices.map((inv) => (
                      <tr key={inv.id} className="hover:bg-slate-800/40">
                        <td className="py-3 pr-4 font-mono font-medium text-blue-400">
                          <Link href={`/invoices/${inv.id}`} className="hover:underline">
                            {inv.invoice_number}
                          </Link>
                        </td>
                        <td className="py-3 pr-4 text-slate-200">{inv.vendor_name}</td>
                        <td className="py-3 pr-4 text-slate-400">
                          {formatDate(inv.due_date)}
                          {inv.days_overdue > 0 && (
                            <span className="ml-2 text-xs text-rose-400">({inv.days_overdue}d overdue)</span>
                          )}
                        </td>
                        <td className="py-3 pr-4 text-right font-mono text-slate-200">
                          {formatCurrency(inv.total_amount, inv.currency)}
                        </td>
                        <td className="py-3 pr-4 text-right font-mono text-white">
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

            <div className="mt-4 flex items-center justify-between text-xs text-slate-400">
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
