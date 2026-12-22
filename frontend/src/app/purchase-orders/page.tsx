"use client";

import React, { useEffect, useState } from "react";
import { Search, ShoppingCart } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, EmptyState, Input, Skeleton, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";

interface POItem {
  id: string;
  po_number: string;
  vendor_name: string;
  order_date: string;
  total_amount: string;
  currency: string;
  status: string;
  item_count: number;
  grn_count: number;
}

export default function PurchaseOrdersPage() {
  const [items, setItems] = useState<POItem[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const qs = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    apiFetch<{ items: POItem[] }>(`/api/analytics/purchase-orders${qs}`)
      .then((res) => {
        if (active) {
          setItems(res.items);
          setLoading(false);
        }
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [search]);

  return (
    <AppShell>
      <div className="space-y-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Purchase Orders</h1>
          <p className="text-xs text-[#737B75] mt-0.5">
            Procurement commitments used in deterministic 3-way invoice matching.
          </p>
        </div>
        <Card>
          <CardContent className="p-3.5">
            <div className="relative max-w-sm">
              <Search className="h-3.5 w-3.5 text-[#737B75] absolute left-3 top-2.5" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search PO number..."
                className="pl-8 text-xs"
              />
            </div>
          </CardContent>
        </Card>
        {loading ? (
          <Skeleton className="h-64" />
        ) : items.length === 0 ? (
          <EmptyState icon={<ShoppingCart className="h-8 w-8" />} title="No purchase orders found" description="No POs match your search criteria." />
        ) : (
          <Card>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#E5E7E2] bg-[#FAFAF7] text-[11px] font-semibold text-[#737B75]">
                  <tr>
                    <th className="px-4 py-3">PO Number</th>
                    <th className="px-4 py-3">Vendor</th>
                    <th className="px-4 py-3">Order Date</th>
                    <th className="px-4 py-3">Amount</th>
                    <th className="px-4 py-3">Line Items</th>
                    <th className="px-4 py-3">Goods Receipts</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E7E2]">
                  {items.map((po) => (
                    <tr key={po.id} className="hover:bg-[#FAFAF7]">
                      <td className="px-4 py-3 font-mono font-semibold text-[#166534]">{po.po_number}</td>
                      <td className="px-4 py-3 font-medium text-[#202722]">{po.vendor_name}</td>
                      <td className="px-4 py-3 text-[#737B75]">{po.order_date}</td>
                      <td className="px-4 py-3 font-semibold tabular-nums">{formatCurrency(po.total_amount, po.currency)}</td>
                      <td className="px-4 py-3">{po.item_count}</td>
                      <td className="px-4 py-3">{po.grn_count}</td>
                      <td className="px-4 py-3"><Badge tone={statusTone(po.status)}>{po.status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
