"use client";

import React, { useEffect, useState } from "react";
import { BookOpen, Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Skeleton } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";

interface PolicyDoc {
  id: string;
  title: string;
  category: string;
  filename: string;
  version: string;
  status: string;
  chunk_count: number;
}

interface Passage {
  document_title: string;
  version: string;
  section_title?: string;
  score: number;
  content: string;
}

export default function KnowledgeBasePage() {
  const [docs, setDocs] = useState<PolicyDoc[]>([]);
  const [query, setQuery] = useState("");
  const [passages, setPassages] = useState<Passage[]>([]);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    let active = true;
    apiFetch<PolicyDoc[]>("/api/policies")
      .then((res) => {
        if (active) {
          setDocs(res);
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

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (query.trim().length < 2) return;
    setSearching(true);
    try {
      const res = await apiFetch<{ passages: Passage[] }>(
        `/api/policies/search?q=${encodeURIComponent(query.trim())}`
      );
      setPassages(res.passages);
    } finally {
      setSearching(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#202722]">Policy Knowledge Base (Hybrid RAG)</h1>
          <p className="text-xs text-[#737B75] mt-0.5">
            Versioned finance policies indexed with BM25 + FAISS Reciprocal Rank Fusion & Cross-Encoder reranking.
          </p>
        </div>

        <Card>
          <CardContent className="p-4">
            <form onSubmit={(e) => void handleSearch(e)} className="flex gap-2">
              <div className="relative flex-1">
                <Search className="h-3.5 w-3.5 text-[#737B75] absolute left-3 top-2.5" />
                <Input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Query approval limits, procurement rules, or compliance thresholds..."
                  className="pl-8 text-xs"
                />
              </div>
              <Button type="submit" disabled={searching} className="text-xs">
                {searching ? "Searching..." : "Search Policies"}
              </Button>
            </form>
            {passages.length > 0 && (
              <div className="mt-4 space-y-2.5">
                {passages.map((p, i) => (
                  <div key={i} className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#166534]">{p.document_title} (v{p.version})</span>
                      <Badge tone="default">Score: {p.score.toFixed(2)}</Badge>
                    </div>
                    <p className="text-[#4A534C]">{p.content}</p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {loading ? (
          <Skeleton className="h-48" />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {docs.map((d) => (
              <Card key={d.id}>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <BookOpen className="h-4 w-4 text-[#166534]" />
                    {d.title}
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-[#737B75] space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span>Version: {d.version}</span>
                    <Badge tone="success">{d.status}</Badge>
                  </div>
                  <div>Category: {d.category}</div>
                  <div>Indexed Chunks: {d.chunk_count}</div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
