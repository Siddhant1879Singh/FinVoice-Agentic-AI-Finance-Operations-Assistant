"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";

interface ProviderStatus {
  llm: Record<string, unknown>;
  voice: Record<string, unknown>;
  integrations: Record<string, unknown>;
  policies: Record<string, unknown>;
}

export default function SettingsPage() {
  const [status, setStatus] = useState<ProviderStatus | null>(null);

  useEffect(() => {
    apiFetch<ProviderStatus>("/api/settings/status").then(setStatus);
  }, []);

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Platform Configuration</h1>
          <p className="text-sm text-slate-400">
            Active LLM, Voice AI, integration providers, and deterministic compliance thresholds.
          </p>
        </div>

        {!status ? (
          <div className="text-sm text-slate-400">Loading configuration...</div>
        ) : (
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
                <CardContent className="space-y-2 text-sm">
                  {Object.entries(obj).map(([k, v]) => (
                    <div key={k} className="flex items-center justify-between border-b border-slate-800/60 pb-1.5">
                      <span className="font-mono text-xs text-slate-400">{k}</span>
                      <Badge tone={v === true ? "success" : v === false ? "warning" : "info"}>{String(v)}</Badge>
                    </div>
                  ))}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
