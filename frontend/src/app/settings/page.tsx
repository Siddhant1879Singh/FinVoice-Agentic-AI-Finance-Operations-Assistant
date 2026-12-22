"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";

interface ProviderStatus {
  llm: Record<string, unknown>;
  voice: Record<string, unknown>;
  integrations: Record<string, unknown>;
  policies: Record<string, unknown>;
}

export default function SettingsPage() {
  const [status, setStatus] = useState<ProviderStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiFetch<ProviderStatus>("/api/settings/status")
      .then((res) => {
        if (active) setStatus(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load configuration");
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Platform Configuration</h1>
          <p className="text-xs text-[#737B75] mt-0.5">
            Active LLM, Voice AI, integration providers, and deterministic compliance thresholds.
          </p>
        </div>

        {error && (
          <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3.5 text-xs text-[#B91C1C]">
            {error}
          </div>
        )}

        {!status && !error ? (
          <Skeleton className="h-64" />
        ) : (
          status && (
            <div className="grid gap-4 md:grid-cols-2">
              {(
                [
                  ["LLM Orchestration", status.llm],
                  ["Voice AI (LiveKit / STT / TTS)", status.voice],
                  ["External Integrations", status.integrations],
                  ["Compliance Thresholds", status.policies],
                ] as const
              ).map(([title, obj]) => (
                <Card key={title}>
                  <CardHeader>
                    <CardTitle>{title}</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-xs">
                    {Object.entries(obj).map(([k, v]) => (
                      <div key={k} className="flex items-center justify-between border-b border-[#E5E7E2] pb-2 last:border-0 last:pb-0">
                        <span className="font-mono text-[#737B75]">{k}</span>
                        <Badge tone={v === true ? "success" : v === false ? "warning" : "default"}>
                          {String(v)}
                        </Badge>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              ))}
            </div>
          )
        )}
      </div>
    </AppShell>
  );
}
