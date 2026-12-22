"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Lock, ShieldAlert, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, CardHeader, CardTitle, Skeleton, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import type { ApprovalItem, ReconciliationExceptionItem } from "@/types";

export default function CompliancePage() {
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [exceptions, setExceptions] = useState<ReconciliationExceptionItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<{ items: ApprovalItem[] }>("/api/approvals?status=pending"),
      apiFetch<{ items: ReconciliationExceptionItem[] }>("/api/reconciliation/exceptions?review_status=OPEN"),
    ])
      .then(([appRes, excRes]) => {
        if (!active) return;
        setApprovals(appRes.items);
        setExceptions(excRes.items);
        setLoading(false);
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
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Compliance & Financial Controls</h1>
          <p className="text-xs text-[#737B75] mt-0.5">
            SHA-256 payload-bound HITL approvals, RBAC enforcement, and deterministic financial guardrails.
          </p>
        </div>

        {loading ? (
          <Skeleton className="h-64" />
        ) : (
          <>
            <div className="grid gap-4 md:grid-cols-3">
              <Card>
                <CardContent className="p-4 flex items-start gap-3">
                  <ShieldCheck className="h-5 w-5 text-[#166534] shrink-0 mt-0.5" />
                  <div>
                    <div className="text-xs font-semibold text-[#202722]">Deterministic Validation Gate</div>
                    <p className="text-[11px] text-[#737B75] mt-1">
                      AI recommendations are strictly advisory and cannot override currency, tolerance, or duplicate guards.
                    </p>
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4 flex items-start gap-3">
                  <Lock className="h-5 w-5 text-[#166534] shrink-0 mt-0.5" />
                  <div>
                    <div className="text-xs font-semibold text-[#202722]">SHA-256 Approval Binding</div>
                    <p className="text-[11px] text-[#737B75] mt-1">
                      All payment and email approvals are cryptographically bound to exact amounts and expire automatically.
                    </p>
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4 flex items-start gap-3">
                  <CheckCircle2 className="h-5 w-5 text-[#166534] shrink-0 mt-0.5" />
                  <div>
                    <div className="text-xs font-semibold text-[#202722]">Zero Silent Drops</div>
                    <p className="text-[11px] text-[#737B75] mt-1">
                      Competing proposals are explicitly persisted as SUPERSEDED with full rationale and audit trails.
                    </p>
                  </div>
                </CardContent>
              </Card>
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle>Pending Approval Gates ({approvals.length})</CardTitle>
                  <Link href="/approvals" className="text-xs font-medium text-[#166534] hover:underline">
                    Open Queue →
                  </Link>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {approvals.length === 0 ? (
                    <p className="text-xs text-[#737B75] py-4 text-center">No pending approvals.</p>
                  ) : (
                    approvals.slice(0, 5).map((a) => (
                      <div key={a.id} className="flex items-center justify-between rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3 text-xs">
                        <div>
                          <div className="font-semibold text-[#202722]">{a.operation_type}</div>
                          <div className="text-[#737B75]">{a.resource_type} · {a.resource_id.slice(0, 12)}</div>
                        </div>
                        <Badge tone="warning">{a.approval_status}</Badge>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle>Open Control Exceptions ({exceptions.length})</CardTitle>
                  <Link href="/exceptions" className="text-xs font-medium text-[#166534] hover:underline">
                    Investigate →
                  </Link>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {exceptions.length === 0 ? (
                    <p className="text-xs text-[#737B75] py-4 text-center">No open reconciliation exceptions.</p>
                  ) : (
                    exceptions.slice(0, 5).map((ex) => (
                      <div key={ex.id} className="flex items-center justify-between rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3 text-xs">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <ShieldAlert className="h-3.5 w-3.5 text-[#B91C1C]" />
                            <span className="font-mono font-semibold">{ex.record_key}</span>
                          </div>
                          <div className="text-[#737B75] truncate mt-0.5">{ex.explanation}</div>
                        </div>
                        <Badge tone={statusTone(ex.reason_code)} className="ml-2 shrink-0">{ex.reason_code}</Badge>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
