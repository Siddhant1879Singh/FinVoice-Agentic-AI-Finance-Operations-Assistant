"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Play } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";

interface ObservabilityData {
  summary: {
    total_agent_executions: number;
    total_tool_calls: number;
    failed_tool_calls: number;
    avg_agent_duration_ms: number;
  };
  executions: Array<{
    id: string;
    agent_name: string;
    task: string;
    status: string;
    execution_time_ms: number;
    tools: Array<{ id: string; tool_name: string; status: string; execution_time_ms: number }>;
  }>;
}

interface EvalRun {
  id: string;
  name: string;
  prompt_version: string;
  model_name: string;
  total_cases: number;
  passed_cases: number;
  task_completion_rate: number;
  financial_correctness: number;
  groundedness_score: number;
  avg_latency_ms: number;
}

export default function ObservabilityPage() {
  const { user } = useAuth();
  const [obs, setObs] = useState<ObservabilityData | null>(null);
  const [evalRuns, setEvalRuns] = useState<EvalRun[]>([]);
  const [runningEval, setRunningEval] = useState(false);

  const loadAll = useCallback(async () => {
    const [o, e] = await Promise.all([
      apiFetch<ObservabilityData>("/api/analytics/observability"),
      apiFetch<{ runs: EvalRun[] }>("/api/evaluation/runs"),
    ]);
    setObs(o);
    setEvalRuns(e.runs);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiFetch<ObservabilityData>("/api/analytics/observability"),
      apiFetch<{ runs: EvalRun[] }>("/api/evaluation/runs"),
    ]).then(([o, e]) => {
      if (active) {
        setObs(o);
        setEvalRuns(e.runs);
      }
    });
    return () => {
      active = false;
    };
  }, []);

  async function handleRunBenchmark() {
    setRunningEval(true);
    try {
      await apiFetch("/api/evaluation/run", {
        method: "POST",
        body: JSON.stringify({ name: "ui_benchmark_sample", max_cases: 10 }),
      });
      await loadAll();
    } finally {
      setRunningEval(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white">Agent Observability & LLM Evaluations</h1>
            <p className="text-sm text-slate-400">
              Live LangGraph execution traces, tool latencies, and persisted benchmark evaluation runs.
            </p>
          </div>
          {user?.role === "admin" && (
            <Button onClick={() => void handleRunBenchmark()} disabled={runningEval}>
              <Play className="h-4 w-4" />
              {runningEval ? "Running 10-Case Benchmark..." : "Run 10-Case Eval Benchmark"}
            </Button>
          )}
        </div>

        {obs && (
          <div className="grid gap-4 sm:grid-cols-4">
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-slate-400">Agent Executions</div>
                <div className="mt-1 text-2xl font-bold text-white">{obs.summary.total_agent_executions}</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-slate-400">Tool Invocations</div>
                <div className="mt-1 text-2xl font-bold text-blue-400">{obs.summary.total_tool_calls}</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-slate-400">Failed / Blocked Tools</div>
                <div className="mt-1 text-2xl font-bold text-rose-400">{obs.summary.failed_tool_calls}</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-slate-400">Avg Agent Latency</div>
                <div className="mt-1 text-2xl font-bold text-emerald-400">{obs.summary.avg_agent_duration_ms} ms</div>
              </CardContent>
            </Card>
          </div>
        )}

        {/* Evaluation Runs */}
        <Card>
          <CardHeader>
            <CardTitle>Benchmark Evaluation Runs</CardTitle>
          </CardHeader>
          <CardContent>
            {evalRuns.length === 0 ? (
              <p className="text-sm text-slate-500">No evaluation runs recorded yet.</p>
            ) : (
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="py-2 pr-4">Run Name</th>
                    <th className="py-2 pr-4">Cases</th>
                    <th className="py-2 pr-4">Completion</th>
                    <th className="py-2 pr-4">Financial Accuracy</th>
                    <th className="py-2 pr-4">Groundedness</th>
                    <th className="py-2 pr-4">Avg Latency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {evalRuns.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2.5 pr-4 font-medium text-white">{r.name}</td>
                      <td className="py-2.5 pr-4 font-mono">
                        {r.passed_cases}/{r.total_cases}
                      </td>
                      <td className="py-2.5 pr-4">{(r.task_completion_rate * 100).toFixed(0)}%</td>
                      <td className="py-2.5 pr-4 text-emerald-400">{(r.financial_correctness * 100).toFixed(0)}%</td>
                      <td className="py-2.5 pr-4">{(r.groundedness_score * 100).toFixed(0)}%</td>
                      <td className="py-2.5 pr-4 font-mono">{r.avg_latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>

        {/* Agent Execution Traces */}
        <Card>
          <CardHeader>
            <CardTitle>Recent Agent & Tool Traces</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {obs?.executions.slice(0, 15).map((ex) => (
              <div key={ex.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-blue-400">{ex.agent_name}</span>
                    <span className="text-xs text-slate-300">{ex.task}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-slate-400">{ex.execution_time_ms} ms</span>
                    <Badge tone={statusTone(ex.status)}>{ex.status}</Badge>
                  </div>
                </div>
                {ex.tools.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {ex.tools.map((t) => (
                      <Badge key={t.id} tone={statusTone(t.status)}>
                        {t.tool_name} ({t.execution_time_ms}ms)
                      </Badge>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
