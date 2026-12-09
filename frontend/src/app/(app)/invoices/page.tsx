"use client";
import { useState } from "react";
import { Search } from "lucide-react";
import type { InvoiceSummary } from "@/lib/api";
import { useApi, useDebounced } from "@/lib/hooks";
import { InvoiceRow } from "@/components/InvoiceRow";
import { PageTitle } from "@/components/AppShell";
import { Card, Empty, ErrorBox, Input, Spinner } from "@/components/ui";

export default function InvoicesPage() {
  const [q, setQ] = useState("");
  const dq = useDebounced(q, 300);
  const { data, error, loading } = useApi<InvoiceSummary[]>(`/api/invoices?limit=100${dq ? `&q=${encodeURIComponent(dq)}` : ""}`);
  return (
    <div className="space-y-4">
      <PageTitle title="All Bills" hi="सभी बिल" />
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-stone-400" />
        <Input className="pl-10" placeholder="Search customer or bill no." value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : data && (data.length === 0 ? <Empty>No bills found</Empty> : (
        <Card className="divide-y divide-stone-100 p-0">{data.map((i) => <InvoiceRow key={i.id} inv={i} />)}</Card>
      ))}
    </div>
  );
}
