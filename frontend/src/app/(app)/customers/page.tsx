"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Pencil, Phone, Search, UserPlus } from "lucide-react";
import type { Customer } from "@/lib/api";
import { useApi, useDebounced } from "@/lib/hooks";
import { inr } from "@/lib/format";
import { CustomerForm } from "@/components/CustomerPicker";
import { PageTitle } from "@/components/AppShell";
import { Button, cn, Empty, ErrorBox, Input, Spinner } from "@/components/ui";

const initials = (n: string) => n.trim().split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase() ?? "").join("");

export default function CustomersPage() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "pending" | "inactive">("all");
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Customer | null>(null);
  const dq = useDebounced(q, 250);
  const params = new URLSearchParams();
  if (dq) params.set("q", dq);
  if (filter === "pending") params.set("pending_only", "true");
  if (filter === "inactive") params.set("include_inactive", "true");
  const { data, error, loading, reload } = useApi<Customer[]>(`/api/customers?${params}`);
  const list = filter === "inactive" ? data?.filter((c) => !c.is_active) : data;

  return (
    <div className="space-y-4">
      <PageTitle title="Customers" hi="ग्राहक"
        action={<Button size="sm" onClick={() => setAdding(true)}><UserPlus className="h-4 w-4" /> Add</Button>} />
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-stone-400" />
        <Input className="pl-10 text-lg" placeholder="Search name or phone / नाम खोजें" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div className="flex gap-2">
        {([["all", "All"], ["pending", "Baaki pending"], ["inactive", "Deactivated"]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setFilter(k)}
            className={cn("rounded-full px-4 py-1.5 text-[15px] font-semibold", filter === k ? "bg-stone-900 text-white" : "bg-white text-stone-600 ring-1 ring-stone-200")}>{l}</button>
        ))}
      </div>
      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : list && (list.length === 0 ? <Empty>No customers found</Empty> : (
        <>
          <p className="px-1 text-[13px] text-stone-500">{list.length} customer{list.length === 1 ? "" : "s"} · tap a name to open the khata, ✏️ to edit details</p>
          <ul className="space-y-2">
            {list.map((c) => {
              const b = Number(c.balance);
              return (
                <li key={c.id} className="flex items-center gap-3 rounded-2xl bg-white p-3 ring-1 ring-stone-200">
                  <Link href={`/customers/${c.id}`} className="flex min-w-0 flex-1 items-center gap-3">
                    <span className={cn("flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-lg font-bold",
                      c.is_active ? "bg-brand-100 text-brand-800" : "bg-stone-100 text-stone-400")}>{initials(c.name)}</span>
                    <span className="min-w-0">
                      <span className="block truncate text-lg font-semibold">{c.name}</span>
                      <span className="flex items-center gap-1 truncate text-sm text-stone-500">
                        {c.phone ? <><Phone className="h-3.5 w-3.5" /> {c.phone}</> : "No phone"}{c.address ? ` · ${c.address}` : ""}
                      </span>
                      <span className={cn("mt-0.5 inline-block rounded-full px-2 py-0.5 text-[12px] font-semibold",
                        b > 0 ? "bg-red-50 text-red-700" : b < 0 ? "bg-sky-50 text-sky-800" : "bg-stone-100 text-stone-500")}>
                        {b > 0 ? `Baaki ${inr(b)}` : b < 0 ? `Advance ${inr(-b)}` : "Clear"}
                      </span>
                    </span>
                  </Link>
                  <Button variant="outline" size="icon" aria-label={`Edit ${c.name}`} onClick={() => setEditing(c)}>
                    <Pencil className="h-5 w-5" />
                  </Button>
                </li>
              );
            })}
          </ul>
        </>
      ))}
      <CustomerForm open={adding} onClose={() => setAdding(false)} initialName={q} onSaved={(c) => router.push(`/customers/${c.id}`)} />
      <CustomerForm open={!!editing} onClose={() => setEditing(null)} customer={editing} onSaved={() => { setEditing(null); reload(); }} />
    </div>
  );
}
