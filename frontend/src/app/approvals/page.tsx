"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, ShieldAlert, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { ApprovalItem } from "@/types";

export default function ApprovalsPage() {
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("pending");
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadApprovals = useCallback(async () => {
    setLoading(true);
    try {
      const q = statusFilter ? `?status=${statusFilter}` : "";
      const data = await apiFetch<ApprovalItem[]>(`/api/approvals${q}`);
      setApprovals(data);
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    let active = true;
    const q = statusFilter ? `?status=${statusFilter}` : "";
    apiFetch<ApprovalItem[]>(`/api/approvals${q}`)
      .then((data) => {
        if (active) {
          setApprovals(data);
          setLoading(false);
        }
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [statusFilter]);

  async function decide(id: string, action: "approve" | "reject") {
    setMessage(null);
    try {
      await apiFetch(`/api/approvals/${id}/${action}`, {
        method: "POST",
        body: JSON.stringify({ note: `${action}d via Approvals Console` }),
      });
      setMessage(`Approval ${id} ${action}d successfully.`);
      await loadApprovals();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : `Failed to ${action}`);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Human-in-the-Loop Approvals</h1>
            <p className="text-xs text-[#737B75] mt-0.5">
              Payload-bound, expiry-enforced approval queue for payments and external vendor emails.
            </p>
          </div>
          <div className="flex gap-2">
            {["pending", "approved", "rejected", ""].map((st) => (
              <Button
                key={st || "all"}
                variant={statusFilter === st ? "primary" : "outline"}
                onClick={() => setStatusFilter(st)}
              >
                {st ? st.charAt(0).toUpperCase() + st.slice(1) : "All"}
              </Button>
            ))}
          </div>
        </div>

        {message && (
          <div className="rounded-xl border border-[#BBF7D0] bg-[#ECFDF5] px-4 py-3 text-xs text-[#166534]">
            {message}
          </div>
        )}

        {loading ? (
          <div className="text-xs text-[#737B75]">Loading approvals...</div>
        ) : approvals.length === 0 ? (
          <Card>
            <CardContent className="p-8 text-center text-xs text-[#737B75]">
              No {statusFilter || ""} approval requests found.
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-4">
            {approvals.map((app) => (
              <Card key={app.id}>
                <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <ShieldAlert className="h-5 w-5 text-[#B45309]" />
                    <div>
                      <CardTitle className="text-sm">
                        {app.operation_type.toUpperCase()} — {app.resource_type} ({app.resource_id})
                      </CardTitle>
                      <div className="text-xs text-[#737B75]">
                        Requested by {app.requester_name || app.requested_by} • Expires {formatDate(app.expires_at)}
                      </div>
                    </div>
                  </div>
                  <Badge tone={statusTone(app.approval_status)}>{app.approval_status}</Badge>
                </CardHeader>
                <CardContent className="space-y-3">
                  <pre className="overflow-x-auto rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3 text-xs text-[#202722]">
                    {JSON.stringify(app.payload, null, 2)}
                  </pre>
                  {app.approval_status === "pending" && (
                    <div className="flex gap-2">
                      <Button variant="primary" onClick={() => void decide(app.id, "approve")}>
                        <Check className="h-4 w-4" />
                        Approve & Execute
                      </Button>
                      <Button variant="danger" onClick={() => void decide(app.id, "reject")}>
                        <X className="h-4 w-4" />
                        Reject
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
