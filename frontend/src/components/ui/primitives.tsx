import React from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[#E5E7E2] bg-white shadow-[0_1px_2px_rgba(32,39,34,0.04)]",
        className
      )}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex flex-col space-y-1 px-5 pt-5 pb-3", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-sm font-semibold tracking-tight text-[#202722]", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("px-5 pb-5 pt-1", className)} {...props} />;
}

type ButtonVariant = "primary" | "secondary" | "outline" | "danger" | "ghost";

export function Button({
  className,
  variant = "primary",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  const variants: Record<ButtonVariant, string> = {
    primary: "bg-[#166534] hover:bg-[#14532D] text-white shadow-xs",
    secondary: "bg-[#F3F4F0] hover:bg-[#E7E9E3] text-[#202722] border border-[#E5E7E2]",
    outline: "border border-[#D7DBD3] bg-white hover:bg-[#F8F8F5] text-[#202722]",
    danger: "bg-[#B91C1C] hover:bg-[#991B1B] text-white shadow-xs",
    ghost: "bg-transparent hover:bg-[#F3F4F0] text-[#4A534C]",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-all duration-150 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer",
        variants[variant],
        className
      )}
      {...props}
    />
  );
}

export function Input({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "w-full rounded-lg border border-[#D7DBD3] bg-white px-3 py-2 text-sm text-[#202722] placeholder:text-[#9CA39E] focus:border-[#166534] focus:outline-none focus:ring-2 focus:ring-[#166534]/15 transition-shadow",
        className
      )}
      {...props}
    />
  );
}

export function Select({ className, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "rounded-lg border border-[#D7DBD3] bg-white px-3 py-2 text-sm text-[#202722] focus:border-[#166534] focus:outline-none focus:ring-2 focus:ring-[#166534]/15 transition-shadow",
        className
      )}
      {...props}
    />
  );
}

type BadgeTone = "default" | "success" | "warning" | "danger" | "info";

export function Badge({
  className,
  tone = "default",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: BadgeTone }) {
  const tones: Record<BadgeTone, string> = {
    default: "bg-[#F3F4F0] text-[#4A534C] border-[#E5E7E2]",
    success: "bg-[#ECFDF5] text-[#166534] border-[#BBF7D0]",
    warning: "bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]",
    danger: "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]",
    info: "bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE]",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium",
        tones[tone],
        className
      )}
      {...props}
    />
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-lg bg-[#EAECE6]", className)} />;
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#D7DBD3] bg-[#FAFAF7] px-6 py-12 text-center">
      {icon && <div className="mb-3 text-[#737B75]">{icon}</div>}
      <h4 className="text-sm font-semibold text-[#202722]">{title}</h4>
      <p className="mt-1 max-w-md text-xs text-[#737B75]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function statusTone(status: string): BadgeTone {
  const s = status.toLowerCase();
  if (
    [
      "paid",
      "matched",
      "approved",
      "completed",
      "active",
      "success",
      "fully_reconciled",
      "resolved",
      "exact",
      "exact_matched",
      "received",
    ].includes(s)
  ) {
    return "success";
  }
  if (
    [
      "pending",
      "partially_paid",
      "unreconciled",
      "needs_review",
      "partially_reconciled",
      "in_review",
      "fuzzy_direct",
      "ai_verified",
      "superseded",
      "open",
    ].includes(s)
  ) {
    return "warning";
  }
  if (
    [
      "overdue",
      "mismatch",
      "quantity_mismatch",
      "rejected",
      "failed",
      "blocked",
      "flagged_duplicate",
      "unresolved",
      "validation_failed",
      "likely_duplicate",
      "no_candidate",
      "high",
    ].includes(s)
  ) {
    return "danger";
  }
  return "info";
}
