import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/hooks/useAuth";

export const metadata: Metadata = {
  title: "FinVoice — AI Finance Operations Platform",
  description:
    "Autonomous financial operations, multi-source reconciliation, deterministic validation, RAG policy intelligence, and HITL approvals.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col bg-[#F8F8F5] text-[#202722] font-sans">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
