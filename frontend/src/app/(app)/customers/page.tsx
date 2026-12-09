"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ChevronRight, Search, UserPlus } from "lucide-react";
import type { Customer } from "@/lib/api";
import { useApi, useDebounced } from "@/lib/hooks";
import { inr } from "@/lib/format";
import { CustomerForm } from "@/components/CustomerPicker";
import { PageTitle } from "@/components/AppShell";
import { Button, Card, cn, Empty, ErrorBox, Input, Spinner } from "@/components/ui";

export default function CustomersPage() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "pending" | "inactive">("all");
  const [adding, setAdding] = useState(false);
  const dq = useDebounced(q, 250);
  const params = new URLSearchParams();
  if (dq) params.set("q", dq);
  if (filter === "pending") params.set("pending_only", "true");
  if (filter === "inactive") params.set("include_inactive", "true");
  const { data, error, loading } = useApi<Customer[]>(`/api/customers?${params}`);
  const list = filter === "inactive" ? data?.filter((c) => !c.is_active) : data;

  return (
    <div className="space-y-4">
      <PageTitle title="Customers" hi="ग्राहक" action={<Button size="sm" onClick={() => setAdding(true)}><UserPlus className="h-4 w-4" /> Add</Button>} />
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-stone-400" />
        <Input className="pl-10 text-lg" placeholder="Search name or phone / नाम खोजें" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div className="flex gap-2">
        {([["all", "All"], ["pending", "Baaki pending"], ["inactive", "Deactivated"]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setFilter(k)}
            className={cn("rounded-full px-4 py-1.5 text-[15px] font-semibold", filter === k ? "bg-brand-700 text-white" : "bg-white text-stone-600 ring-1 ring-stone-200")}>{l}</button>
        ))}
      </div>
      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : list && (list.length === 0 ? <Empty>No customers found</Empty> : (
        <Card className="divide-y divide-stone-100 p-0">
          {list.map((c) => {
            const b = Number(c.balance);
            return (
              <Link key={c.id} href={`/customers/${c.id}`} className="flex items-center justify-between gap-3 px-4 py-3.5 active:bg-stone-50">
                <div className="min-w-0">
                  <div className="truncate text-lg font-semibold">{c.name}</div>
                  <div className="text-sm text-stone-500">{c.phone || "No phone"}</div>
                </div>
                <div className="flex shrink-0 items-center gap-1 text-right">
                  <div>
                    <div className={cn("tabular font-bold", b > 0 ? "text-red-700" : b < 0 ? "text-brand-700" : "text-stone-400")}>{inr(Math.abs(b))}</div>
                    <div className="text-[12px] text-stone-500">{b > 0 ? "baaki" : b < 0 ? "advance" : "clear"}</div>
                  </div>
                  <ChevronRight className="h-5 w-5 text-stone-300" />
                </div>
              </Link>
            );
          })}
        </Card>
      ))}
      <CustomerForm open={adding} onClose={() => setAdding(false)} initialName={q} onSaved={(c) => router.push(`/customers/${c.id}`)} />
    </div>
  );
}
