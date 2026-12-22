"use client";

import React, { useState } from "react";
import {
  Bot,
  CheckCircle2,
  Mic,
  MicOff,
  Send,
  ShieldAlert,
  Sparkles,
  Volume2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import type { ChatResponse, Citation, TimelineEvent, VoiceSessionResponse } from "@/types";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  intent?: string;
  timeline?: TimelineEvent[];
  citations?: Citation[];
  approvalRequest?: Record<string, unknown> | null;
}

const SUGGESTED_PROMPTS = [
  "Which invoices are overdue by more than 30 days?",
  "What is our outstanding balance with Acme Technologies?",
  "Reconcile invoice INV-1005 against its purchase order",
  "Detect any duplicate invoices in the system",
  "What is our payment approval policy above 1 lakh?",
  "Send a payment reminder to Acme Technologies for overdue invoices",
];

export default function AssistantPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [voiceActive, setVoiceActive] = useState(false);
  const [voiceSession, setVoiceSession] = useState<VoiceSessionResponse | null>(null);
  const [listening, setListening] = useState(false);
  const [approvalStatus, setApprovalStatus] = useState<Record<string, string>>({});

  async function sendMessage(text: string, mode: "text" | "voice" = "text") {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: trimmed,
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const res = await apiFetch<ChatResponse>("/api/assistant/chat", {
        method: "POST",
        body: JSON.stringify({
          message: trimmed,
          conversation_id: conversationId,
          mode,
        }),
      });
      setConversationId(res.conversation_id);
      const assistantMsg: ChatMessage = {
        id: res.message_id,
        role: "assistant",
        content: res.final_response,
        intent: res.detected_intent,
        timeline: res.timeline,
        citations: res.citations,
        approvalRequest: res.approval_request,
      };
      setMessages((prev) => [...prev, assistantMsg]);

      if (mode === "voice" && typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(res.final_response.replace(/[*#_`]/g, ""));
        window.speechSynthesis.speak(utter);
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          content: err instanceof Error ? err.message : "Failed to reach FinVoice agent graph.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  async function toggleVoiceSession() {
    if (voiceActive) {
      setVoiceActive(false);
      setListening(false);
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      return;
    }

    try {
      const session = await apiFetch<VoiceSessionResponse>("/api/assistant/voice/session", {
        method: "POST",
        body: JSON.stringify({ conversation_id: conversationId }),
      });
      setVoiceSession(session);
      setVoiceActive(true);
    } catch {
      setVoiceActive(false);
    }
  }

  function startBrowserDictation() {
    if (typeof window === "undefined") return;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) return;
    const rec = new SpeechRec();
    rec.lang = "en-US";
    rec.interimResults = false;
    setListening(true);
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    rec.onresult = (event: any) => {
      const transcript = event.results?.[0]?.[0]?.transcript;
      setListening(false);
      if (transcript) {
        void sendMessage(transcript, "voice");
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    rec.start();
  }

  async function handleApprovalDecision(approvalId: string, action: "approve" | "reject") {
    try {
      await apiFetch(`/api/approvals/${approvalId}/${action}`, {
        method: "POST",
        body: JSON.stringify({ note: `${action}d via AI Assistant` }),
      });
      setApprovalStatus((prev) => ({ ...prev, [approvalId]: action === "approve" ? "approved" : "rejected" }));
    } catch (err) {
      setApprovalStatus((prev) => ({
        ...prev,
        [approvalId]: err instanceof Error ? err.message : "Action failed",
      }));
    }
  }

  return (
    <AppShell>
      <div className="grid gap-6 lg:grid-cols-3 h-[calc(100vh-8rem)]">
        {/* Conversation Panel */}
        <div className="lg:col-span-2 flex flex-col rounded-xl border border-[#E5E7E2] bg-white shadow-[0_1px_2px_rgba(32,39,34,0.04)] overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#E5E7E2] px-5 py-3.5 bg-[#FAFAF7]">
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-[#ECFDF5] p-1.5 text-[#166534]">
                <Bot className="h-4 w-4" />
              </div>
              <div>
                <div className="text-sm font-semibold text-[#202722]">FinVoice Multi-Agent Assistant</div>
                <div className="text-[11px] text-[#737B75]">
                  LangGraph Supervisor → Research, Finance, Compliance, Invoice &amp; Evaluator Agents
                </div>
              </div>
            </div>
            <Button variant={voiceActive ? "danger" : "outline"} onClick={() => void toggleVoiceSession()} className="text-xs py-1.5">
              {voiceActive ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
              {voiceActive ? "End Voice" : "Voice Mode"}
            </Button>
          </div>

          {voiceActive && voiceSession && (
            <div className="flex items-center justify-between border-b border-[#BBF7D0] bg-[#ECFDF5] px-5 py-2.5 text-xs">
              <div className="flex items-center gap-2 text-[#166534]">
                <Volume2 className="h-4 w-4" />
                <span>
                  Room: <span className="font-mono">{voiceSession.room_name}</span> ({voiceSession.mode})
                </span>
              </div>
              <Button variant="primary" onClick={startBrowserDictation} disabled={listening || loading} className="py-1 text-xs">
                {listening ? "Listening..." : "Push to Speak"}
              </Button>
            </div>
          )}

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {messages.length === 0 && (
              <div className="flex h-full flex-col items-center justify-center text-center space-y-4">
                <div className="rounded-full bg-[#ECFDF5] p-3 text-[#166534]">
                  <Sparkles className="h-7 w-7" />
                </div>
                <div>
                  <h2 className="text-base font-semibold text-[#202722]">Ask FinVoice to analyze or reconcile</h2>
                  <p className="text-xs text-[#737B75] max-w-md mt-1">
                    All monetary calculations run deterministically in Python Decimal, and sensitive actions require your
                    explicit approval.
                  </p>
                </div>
                <div className="grid gap-2 sm:grid-cols-2 max-w-2xl">
                  {SUGGESTED_PROMPTS.map((p) => (
                    <button
                      key={p}
                      onClick={() => void sendMessage(p)}
                      className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] px-3 py-2 text-left text-xs text-[#4A534C] hover:border-[#166534]/50 hover:text-[#202722] transition-colors cursor-pointer"
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div
                  className={`max-w-[85%] rounded-xl px-4 py-3 text-xs space-y-2.5 ${
                    m.role === "user"
                      ? "bg-[#166534] text-white"
                      : "border border-[#E5E7E2] bg-[#FAFAF7] text-[#202722]"
                  }`}
                >
                  {m.intent && (
                    <div className="flex items-center gap-2">
                      <Badge tone="success">{m.intent}</Badge>
                    </div>
                  )}
                  <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>

                  {/* Citations */}
                  {m.citations && m.citations.length > 0 && (
                    <div className="border-t border-[#E5E7E2] pt-2 space-y-1">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-[#737B75]">
                        Policy Citations
                      </div>
                      {m.citations.map((c, idx) => (
                        <div key={idx} className="rounded bg-white border border-[#E5E7E2] px-2.5 py-1.5 text-xs text-[#4A534C]">
                          <span className="font-semibold text-[#166534]">{c.document_title}</span>
                          {c.section_title ? ` — ${c.section_title}` : ""}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* HITL Approval Card */}
                  {m.approvalRequest && Boolean(m.approvalRequest.approval_id) && (
                    <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] p-3 space-y-2">
                      <div className="flex items-center gap-2 text-xs font-semibold text-[#B45309]">
                        <ShieldAlert className="h-4 w-4" />
                        Human Approval Required ({String(m.approvalRequest.operation_type || "action")})
                      </div>
                      {approvalStatus[String(m.approvalRequest.approval_id)] ? (
                        <div className="flex items-center gap-1.5 text-xs text-[#166534]">
                          <CheckCircle2 className="h-4 w-4" />
                          Status: {approvalStatus[String(m.approvalRequest.approval_id)]}
                        </div>
                      ) : (
                        <div className="flex gap-2">
                          <Button
                            variant="primary"
                            className="py-1 text-xs"
                            onClick={() =>
                              void handleApprovalDecision(String(m.approvalRequest?.approval_id), "approve")
                            }
                          >
                            Approve &amp; Execute
                          </Button>
                          <Button
                            variant="danger"
                            className="py-1 text-xs"
                            onClick={() =>
                              void handleApprovalDecision(String(m.approvalRequest?.approval_id), "reject")
                            }
                          >
                            Reject
                          </Button>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {loading && <div className="text-xs text-[#737B75] animate-pulse">Agents executing workflow...</div>}
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void sendMessage(input);
            }}
            className="flex gap-2 border-t border-[#E5E7E2] p-3.5 bg-[#FAFAF7]"
          >
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about overdue invoices, vendor balances, policy rules, or reconciliation runs..."
              disabled={loading}
              className="text-xs"
            />
            <Button type="submit" disabled={loading || !input.trim()}>
              <Send className="h-4 w-4" />
            </Button>
          </form>
        </div>

        {/* Agent Execution Timeline */}
        <Card className="flex flex-col overflow-hidden">
          <CardHeader className="border-b border-[#E5E7E2] bg-[#FAFAF7]">
            <CardTitle className="text-sm">Agent Execution Timeline</CardTitle>
          </CardHeader>
          <CardContent className="flex-1 overflow-y-auto pt-4 space-y-3">
            {messages
              .filter((m) => m.timeline && m.timeline.length > 0)
              .slice(-1)
              .flatMap((m) => m.timeline || [])
              .map((ev, idx) => (
                <div key={idx} className="rounded-lg border border-[#E5E7E2] bg-[#FAFAF7] p-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#166534]">{ev.agent}</span>
                    <Badge tone={ev.status === "completed" ? "success" : "info"}>{ev.status}</Badge>
                  </div>
                  <div className="text-xs text-[#202722]">{ev.task}</div>
                  {ev.details && <div className="text-[11px] text-[#737B75]">{ev.details}</div>}
                </div>
              ))}
            {messages.filter((m) => m.timeline && m.timeline.length > 0).length === 0 && (
              <p className="text-xs text-[#737B75]">
                Run a query to inspect step-by-step multi-agent delegation and tool execution traces.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
