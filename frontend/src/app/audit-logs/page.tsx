"use client";

import React, { useEffect, useState } from "react";
import { ScrollText } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, EmptyState, Select, Skeleton } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatDate } from "@/lib/utils";

interface AuditLogItem {
  id: string;
  user_name: string;
  action: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, unknown>;
  timestamp: string;
}

export default function AuditLogsPage() {
  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [resourceFilter, setResourceFilter] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const qs = resourceFilter ? `?resource_type=${encodeURIComponent(resourceFilter)}` : "";
    apiFetch<{ items: AuditLogItem[] }>(`/api/analytics/audit-logs${qs}`)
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
  }, [resourceFilter]);

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Immutable Audit Logs</h1>
            <p className="text-xs text-[#737B75] mt-0.5">
              Complete trace of financial approvals, reconciliation runs, exception resolutions, and policy checks.
            </p>
          </div>
          <Select value={resourceFilter} onChange={(e) => setResourceFilter(e.target.value)} className="text-xs">
            <option value="">All Resource Types</option>
            <option value="reconciliation_run">Reconciliation Runs</option>
            <option value="reconciliation_exception">Exception Reviews</option>
            <option value="approval">Approvals</option>
            <option value="invoice">Invoices</option>
            <option value="payment">Payments</option>
          </Select>
        </div>

        {loading ? (
          <Skeleton className="h-64" />
        ) : items.length === 0 ? (
          <EmptyState icon={<ScrollText className="h-8 w-8" />} title="No audit events" description="No audit log entries match your filter." />
        ) : (
          <Card>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#E5E7E2] bg-[#FAFAF7] text-[11px] font-semibold text-[#737B75]">
                  <tr>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3">Actor</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Resource</th>
                    <th className="px-4 py-3">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E7E2]">
                  {items.map((log) => (
                    <tr key={log.id} className="hover:bg-[#FAFAF7]">
                      <td className="px-4 py-3 text-[#737B75] whitespace-nowrap">{formatDate(log.timestamp)}</td>
                      <td className="px-4 py-3 font-medium text-[#202722]">{log.user_name}</td>
                      <td className="px-4 py-3 font-mono text-[#166534]">{log.action}</td>
                      <td className="px-4 py-3">
                        <Badge tone="default" className="font-mono text-[10px] mr-1.5">{log.resource_type}</Badge>
                        <span className="font-mono text-[11px] text-[#737B75]">{log.resource_id.slice(0, 12)}</span>
                      </td>
                      <td className="px-4 py-3 text-[11px] text-[#4A534C] max-w-md truncate">
                        {JSON.stringify(log.details)}
                      </td>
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
