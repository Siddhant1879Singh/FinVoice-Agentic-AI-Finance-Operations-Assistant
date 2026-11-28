"use client";

import React, { useEffect, useState } from "react";
import { Building2, Mail, Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, CardContent, CardHeader, CardTitle, Input, statusTone } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import type { VendorListItem } from "@/types";

export default function VendorsPage() {
  const [vendors, setVendors] = useState<VendorListItem[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const params = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    apiFetch<{ items?: VendorListItem[] } | VendorListItem[]>(`/api/vendors${params}`)
      .then((res) => {
        setVendors(Array.isArray(res) ? res : res.items || []);
      })
      .finally(() => setLoading(false));
  }, [search]);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white">Vendor Directory</h1>
            <p className="text-sm text-slate-400">Active suppliers, tax identifiers, and contact points.</p>
          </div>
          <div className="relative w-72">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search vendors..."
              className="pl-9"
            />
          </div>
        </div>

        {loading ? (
          <div className="text-sm text-slate-400">Loading vendors...</div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {vendors.map((v) => (
              <Card key={v.id}>
                <CardHeader className="flex flex-row items-start justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="rounded-lg bg-slate-800 p-2 text-blue-400">
                      <Building2 className="h-4 w-4" />
                    </div>
                    <div>
                      <CardTitle className="text-sm">{v.name}</CardTitle>
                      <div className="text-xs text-slate-400">{v.contact_person || "Accounts Dept"}</div>
                    </div>
                  </div>
                  <Badge tone={statusTone(v.status)}>{v.status}</Badge>
                </CardHeader>
                <CardContent className="space-y-1.5 text-xs text-slate-400">
                  <div className="flex items-center gap-1.5">
                    <Mail className="h-3.5 w-3.5" />
                    <span className="truncate">{v.email}</span>
                  </div>
                  {v.tax_identifier && <div className="font-mono text-slate-500">Tax ID: {v.tax_identifier}</div>}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
