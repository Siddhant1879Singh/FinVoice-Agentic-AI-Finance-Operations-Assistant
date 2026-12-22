"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeftRight, ChevronLeft, ChevronRight, Search } from "lucide-react";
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
import type { CanonicalTransactionItem } from "@/types";

function TransactionsContent() {
  const searchParams = useSearchParams();
  const initialSearch = searchParams.get("search") || "";

  const [items, setItems] = useState<CanonicalTransactionItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState(initialSearch);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const qs = new URLSearchParams({ page: String(page), page_size: "20" });
    if (statusFilter) qs.set("status", statusFilter);
    if (search.trim()) qs.set("search", search.trim());

    apiFetch<{ items: CanonicalTransactionItem[]; meta: { total: number } }>(
      `/api/reconciliation/transactions?${qs.toString()}`
    )
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotal(res.meta.total);
        setLoading(false);
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page, statusFilter, search]);

  const totalPages = Math.max(1, Math.ceil(total / 20));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Canonical Transaction Explorer</h1>
          <p className="text-xs text-[#737B75] mt-0.5">
            De-duplicated business transactions linking General Ledger, Bank Statements, and Supplier Invoices.
          </p>
        </div>
        <Link href="/reconciliation">
          <Button variant="outline" className="text-xs">
            Run New Reconciliation
          </Button>
        </Link>
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="p-3.5 flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-56">
            <Search className="h-3.5 w-3.5 text-[#737B75] absolute left-3 top-2.5" />
            <Input
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
              placeholder="Search by canonical ID, counterparty, or entity..."
              className="pl-8 text-xs"
            />
          </div>
          <Select
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
            className="text-xs"
          >
            <option value="">All Statuses</option>
            <option value="FULLY_RECONCILED">Fully Reconciled</option>
            <option value="PARTIALLY_RECONCILED">Partially Reconciled</option>
            <option value="UNRESOLVED">Unresolved</option>
          </Select>
        </CardContent>
      </Card>

      {loading ? (
        <Skeleton className="h-64" />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<ArrowLeftRight className="h-8 w-8" />}
          title="No canonical transactions found"
          description="Run a multi-source reconciliation to group Ledger, Bank, and Invoice records into canonical transactions."
          action={
            <Link href="/reconciliation">
              <Button className="text-xs">Go to Reconciliation Workspace</Button>
            </Link>
          }
        />
      ) : (
        <Card>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E5E7E2] bg-[#FAFAF7] text-[11px] font-semibold text-[#737B75]">
                <tr>
                  <th className="px-4 py-3">Canonical ID</th>
                  <th className="px-4 py-3">Vendor / Counterparty</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Canonical Amount</th>
                  <th className="px-4 py-3">Linked Sources</th>
                  <th className="px-4 py-3">Method</th>
                  <th className="px-4 py-3">Confidence</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E7E2]">
                {items.map((tx) => (
                  <tr key={tx.id} className="hover:bg-[#FAFAF7]">
                    <td className="px-4 py-3 font-mono font-medium">
                      <Link href={`/transactions/${tx.id}`} className="text-[#166534] hover:underline">
                        {tx.canonical_key}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-[#202722]">{tx.counterparty}</div>
                      {tx.canonical_entity && (
                        <div className="text-[10px] text-[#737B75]">{tx.canonical_entity}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-[#737B75]">{tx.transaction_date}</td>
                    <td className="px-4 py-3 font-semibold tabular-nums">
                      {formatCurrency(tx.canonical_amount, tx.currency)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {tx.ledger_record_ids.length > 0 && <Badge tone="default">L:{tx.ledger_record_ids.length}</Badge>}
                        {tx.bank_record_ids.length > 0 && <Badge tone="info">B:{tx.bank_record_ids.length}</Badge>}
                        {tx.invoice_record_ids.length > 0 && <Badge tone="success">I:{tx.invoice_record_ids.length}</Badge>}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone={statusTone(tx.match_stage)}>{tx.match_stage}</Badge>
                    </td>
                    <td className="px-4 py-3 tabular-nums">{(tx.confidence * 100).toFixed(0)}%</td>
                    <td className="px-4 py-3">
                      <Badge tone={statusTone(tx.reconciliation_status)}>{tx.reconciliation_status}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
          <div className="flex items-center justify-between border-t border-[#E5E7E2] px-4 py-3 text-xs text-[#737B75]">
            <span>
              Showing {items.length} of {total} canonical transactions
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                className="px-2 py-1 text-xs"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </Button>
              <span>
                Page {page} of {totalPages}
              </span>
              <Button
                variant="outline"
                className="px-2 py-1 text-xs"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}

export default function TransactionsPage() {
  return (
    <AppShell>
      <Suspense fallback={<Skeleton className="h-64" />}>
        <TransactionsContent />
      </Suspense>
    </AppShell>
  );
}
