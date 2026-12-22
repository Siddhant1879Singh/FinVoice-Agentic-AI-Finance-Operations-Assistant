"use client";

import React, { useEffect, useState } from "react";
import { PackageCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, EmptyState, Skeleton, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";

interface GRNItem {
  id: string;
  receipt_number: string;
  po_number: string;
  vendor_name: string;
  received_date: string;
  received_quantity: string;
  status: string;
  notes?: string | null;
}

export default function GoodsReceiptsPage() {
  const [items, setItems] = useState<GRNItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    apiFetch<{ items: GRNItem[] }>("/api/analytics/goods-receipts")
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
  }, []);

  return (
    <AppShell>
      <div className="space-y-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Goods Receipts (GRN)</h1>
          <p className="text-xs text-[#737B75] mt-0.5">
            Warehouse & delivery confirmations verified during 3-way invoice reconciliation.
          </p>
        </div>
        {loading ? (
          <Skeleton className="h-64" />
        ) : items.length === 0 ? (
          <EmptyState icon={<PackageCheck className="h-8 w-8" />} title="No goods receipts" description="No GRN records found." />
        ) : (
          <Card>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#E5E7E2] bg-[#FAFAF7] text-[11px] font-semibold text-[#737B75]">
                  <tr>
                    <th className="px-4 py-3">Receipt #</th>
                    <th className="px-4 py-3">PO Number</th>
                    <th className="px-4 py-3">Vendor</th>
                    <th className="px-4 py-3">Received Date</th>
                    <th className="px-4 py-3">Quantity</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E7E2]">
                  {items.map((g) => (
                    <tr key={g.id} className="hover:bg-[#FAFAF7]">
                      <td className="px-4 py-3 font-mono font-semibold text-[#166534]">{g.receipt_number}</td>
                      <td className="px-4 py-3 font-mono">{g.po_number}</td>
                      <td className="px-4 py-3 font-medium text-[#202722]">{g.vendor_name}</td>
                      <td className="px-4 py-3 text-[#737B75]">{g.received_date}</td>
                      <td className="px-4 py-3 tabular-nums">{g.received_quantity}</td>
                      <td className="px-4 py-3"><Badge tone={statusTone(g.status)}>{g.status}</Badge></td>
                      <td className="px-4 py-3 text-[#737B75]">{g.notes || "—"}</td>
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
