"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

const DEMO_ACCOUNTS = [
  { label: "Admin", email: "admin@finvoice.ai", pass: "Admin@1234" },
  { label: "Finance Manager", email: "manager@finvoice.ai", pass: "Manager@1234" },
  { label: "Finance Analyst", email: "analyst@finvoice.ai", pass: "Analyst@1234" },
  { label: "Viewer", email: "viewer@finvoice.ai", pass: "Viewer@1234" },
];

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("manager@finvoice.ai");
  const [password, setPassword] = useState("Manager@1234");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#090d16] px-4">
      <Card className="w-full max-w-md border-slate-800">
        <CardHeader className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-blue-600/20 border border-blue-500/40 text-blue-400">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <CardTitle className="text-xl text-white">Sign in to FinVoice</CardTitle>
          <p className="text-xs text-slate-400">Agentic AI Finance Employee Platform</p>
        </CardHeader>
        <CardContent className="space-y-4">
          {error && (
            <div className="rounded-lg border border-rose-800/70 bg-rose-950/60 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Email</label>
              <Input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="manager@finvoice.ai"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Password</label>
              <Input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
              />
            </div>
            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting ? "Signing in..." : "Sign in"}
            </Button>
          </form>

          <div className="pt-2 border-t border-slate-800">
            <p className="mb-2 text-[11px] font-medium uppercase tracking-wider text-slate-500">
              Quick Demo Role Sign-In
            </p>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(acc.pass);
                  }}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1.5 text-left text-xs hover:border-blue-500/50 transition-colors cursor-pointer"
                >
                  <div className="font-medium text-slate-200">{acc.label}</div>
                  <div className="truncate text-[11px] text-slate-500">{acc.email}</div>
                </button>
              ))}
            </div>
          </div>

          <div className="text-center text-xs text-slate-400">
            Need an account?{" "}
            <Link href="/register" className="text-blue-400 hover:underline">
              Register
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
