"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertOctagon,
  ArrowLeftRight,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  Building2,
  CheckSquare,
  ChevronRight,
  FileText,
  GitCompareArrows,
  LayoutDashboard,
  LogOut,
  Menu,
  PackageCheck,
  PanelLeftClose,
  PanelLeftOpen,
  ScrollText,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  X,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { apiFetch } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/primitives";
import type { OverviewAnalytics } from "@/types";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_GROUPS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: "WORKSPACE",
    items: [
      { href: "/", label: "Overview", icon: LayoutDashboard },
      { href: "/analytics", label: "Finance Intelligence", icon: BarChart3 },
    ],
  },
  {
    title: "OPERATIONS",
    items: [
      { href: "/invoices", label: "Invoices", icon: FileText },
      { href: "/reconciliation", label: "Reconciliation", icon: GitCompareArrows },
      { href: "/transactions", label: "Transactions", icon: ArrowLeftRight },
      { href: "/purchase-orders", label: "Purchase Orders", icon: ShoppingCart },
      { href: "/goods-receipts", label: "Goods Receipts", icon: PackageCheck },
      { href: "/vendors", label: "Vendors", icon: Building2 },
    ],
  },
  {
    title: "CONTROL CENTER",
    items: [
      { href: "/approvals", label: "Approvals", icon: CheckSquare },
      { href: "/exceptions", label: "Exceptions", icon: AlertOctagon },
      { href: "/compliance", label: "Compliance", icon: ShieldAlert },
      { href: "/audit-logs", label: "Audit Logs", icon: ScrollText },
    ],
  },
  {
    title: "INTELLIGENCE",
    items: [
      { href: "/assistant", label: "AI Assistant", icon: Bot },
      { href: "/knowledge-base", label: "Knowledge Base", icon: BookOpen },
      { href: "/observability", label: "Evaluation & Performance", icon: Activity },
    ],
  },
  {
    title: "ADMINISTRATION",
    items: [{ href: "/settings", label: "Settings", icon: Settings }],
  },
];

const ROUTE_LABELS: Record<string, string> = {
  "": "Overview",
  analytics: "Finance Intelligence",
  invoices: "Invoices",
  reconciliation: "Reconciliation",
  transactions: "Transactions",
  "purchase-orders": "Purchase Orders",
  "goods-receipts": "Goods Receipts",
  vendors: "Vendors",
  approvals: "Approvals",
  exceptions: "Exceptions",
  compliance: "Compliance",
  "audit-logs": "Audit Logs",
  assistant: "AI Assistant",
  "knowledge-base": "Knowledge Base",
  observability: "Evaluation & Performance",
  settings: "Settings",
};

function AppShellInner({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [notifOpen, setNotifOpen] = useState(false);
  const [alerts, setAlerts] = useState<{ approvals: number; exceptions: number }>({
    approvals: 0,
    exceptions: 0,
  });

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  useEffect(() => {
    if (!user) return;
    let active = true;
    apiFetch<OverviewAnalytics>("/api/analytics/overview")
      .then((res) => {
        if (!active) return;
        setAlerts({
          approvals: res.pending_approvals || 0,
          exceptions: res.reconciliation?.pending_exceptions || 0,
        });
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [user, pathname]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8F8F5] text-sm text-[#737B75]">
        Loading FinVoice workspace...
      </div>
    );
  }

  if (!user) {
    return null;
  }

  const segments = pathname.split("/").filter(Boolean);
  const totalAlerts = alerts.approvals + alerts.exceptions;

  function handleGlobalSearch(e: React.FormEvent) {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    if (q.toUpperCase().startsWith("INV-")) {
      router.push(`/invoices?search=${encodeURIComponent(q)}`);
    } else {
      router.push(`/transactions?search=${encodeURIComponent(q)}`);
    }
  }

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white border-r border-[#E5E7E2]">
      <div className="flex items-center justify-between px-4 py-4 border-b border-[#E5E7E2]">
        <Link href="/" className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#166534] text-white shadow-xs">
            <ShieldCheck className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-tight text-[#202722]">FinVoice</div>
              <div className="truncate text-[10px] font-medium uppercase tracking-wider text-[#737B75]">
                Finance Operations 2.0
              </div>
            </div>
          )}
        </Link>
        <button
          onClick={() => setCollapsed((c) => !c)}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden lg:inline-flex rounded-md p-1.5 text-[#737B75] hover:bg-[#F3F4F0] hover:text-[#202722] cursor-pointer"
        >
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </button>
        <button
          onClick={() => setMobileOpen(false)}
          className="lg:hidden rounded-md p-1.5 text-[#737B75] hover:bg-[#F3F4F0] cursor-pointer"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.title}>
            {!collapsed && (
              <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#8C948E]">
                {group.title}
              </div>
            )}
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const active =
                  item.href === "/"
                    ? pathname === "/"
                    : pathname === item.href || pathname.startsWith(`${item.href}/`);
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    title={collapsed ? item.label : undefined}
                    className={cn(
                      "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors",
                      active
                        ? "bg-[#ECFDF5] text-[#166534] border border-[#BBF7D0]"
                        : "text-[#4A534C] hover:bg-[#F3F4F0] hover:text-[#202722]"
                    )}
                  >
                    <Icon className={cn("h-4 w-4 shrink-0", active ? "text-[#166534]" : "text-[#737B75]")} />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-[#E5E7E2] p-3 space-y-2.5 bg-[#FAFAF7]">
        {!collapsed && (
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-[#202722]">{user.name}</div>
              <div className="truncate text-[11px] text-[#737B75]">{user.email}</div>
            </div>
            <Badge tone="success" className="shrink-0 capitalize text-[10px]">
              {user.role.replace("_", " ")}
            </Badge>
          </div>
        )}
        <button
          onClick={() => void logout()}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-[#E5E7E2] bg-white px-3 py-1.5 text-xs font-medium text-[#4A534C] hover:bg-[#F3F4F0] hover:text-[#202722] transition-colors cursor-pointer"
        >
          <LogOut className="h-3.5 w-3.5" />
          {!collapsed && <span>Sign out</span>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F8F8F5] text-[#202722]">
      <aside className={cn("hidden lg:block shrink-0 transition-all duration-200", collapsed ? "w-16" : "w-64")}>
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/30" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-64 h-full">{sidebarContent}</div>
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-[#E5E7E2] bg-white/95 backdrop-blur-xs px-5 py-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-md p-1.5 text-[#4A534C] hover:bg-[#F3F4F0] cursor-pointer"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="flex items-center gap-1.5 text-xs text-[#737B75] truncate">
              <Link href="/" className="font-medium hover:text-[#202722]">
                FinVoice
              </Link>
              {segments.length === 0 ? (
                <>
                  <ChevronRight className="h-3.5 w-3.5" />
                  <span className="font-semibold text-[#202722]">Overview</span>
                </>
              ) : (
                segments.map((seg, idx) => (
                  <React.Fragment key={seg + idx}>
                    <ChevronRight className="h-3.5 w-3.5 shrink-0" />
                    <span
                      className={cn(
                        "truncate",
                        idx === segments.length - 1 ? "font-semibold text-[#202722]" : "text-[#737B75]"
                      )}
                    >
                      {ROUTE_LABELS[seg] || seg}
                    </span>
                  </React.Fragment>
                ))
              )}
            </div>
          </div>

          <div className="flex items-center gap-3">
            <form onSubmit={handleGlobalSearch} className="hidden sm:flex items-center relative w-64">
              <Search className="h-3.5 w-3.5 text-[#737B75] absolute left-3 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search INV-, CTX-, vendor..."
                className="w-full rounded-lg border border-[#E5E7E2] bg-[#F8F8F5] pl-8 pr-3 py-1.5 text-xs text-[#202722] placeholder:text-[#8C948E] focus:bg-white focus:border-[#166534] focus:outline-none"
              />
            </form>

            <span className="hidden md:inline-flex items-center rounded-md border border-[#E5E7E2] bg-[#F8F8F5] px-2.5 py-1 text-[11px] font-medium text-[#4A534C]">
              Prod Ledger
            </span>

            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                className="relative rounded-lg border border-[#E5E7E2] bg-white p-2 text-[#4A534C] hover:bg-[#F3F4F0] cursor-pointer"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {totalAlerts > 0 && (
                  <span className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#B91C1C] px-1 text-[10px] font-bold text-white">
                    {totalAlerts}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-72 rounded-xl border border-[#E5E7E2] bg-white p-3 shadow-lg z-40">
                  <div className="text-xs font-semibold text-[#202722] pb-2 border-b border-[#E5E7E2]">
                    Action Center
                  </div>
                  <div className="mt-2 space-y-2 text-xs">
                    <Link
                      href="/approvals"
                      onClick={() => setNotifOpen(false)}
                      className="flex items-center justify-between rounded-lg p-2 hover:bg-[#F8F8F5]"
                    >
                      <span className="text-[#4A534C]">Pending HITL Approvals</span>
                      <Badge tone={alerts.approvals > 0 ? "warning" : "default"}>{alerts.approvals}</Badge>
                    </Link>
                    <Link
                      href="/exceptions"
                      onClick={() => setNotifOpen(false)}
                      className="flex items-center justify-between rounded-lg p-2 hover:bg-[#F8F8F5]"
                    >
                      <span className="text-[#4A534C]">Open Recon Exceptions</span>
                      <Badge tone={alerts.exceptions > 0 ? "danger" : "default"}>{alerts.exceptions}</Badge>
                    </Link>
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 min-w-0">
          <div className="mx-auto max-w-7xl px-5 py-6">{children}</div>
        </main>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[#F8F8F5] text-sm text-[#737B75]">
          Loading FinVoice workspace...
        </div>
      }
    >
      <AppShellInner>{children}</AppShellInner>
    </Suspense>
  );
}
