"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { api, type Customer, type Payment } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtDate, inr } from "@/lib/format";
import { CustomerPicker, type PickedCustomer } from "@/components/CustomerPicker";
import { PaymentForm } from "@/components/PaymentSheet";
import { PageTitle } from "@/components/AppShell";
import { Badge, Card, cn, Empty, Spinner } from "@/components/ui";

export default function PaymentsPage() {
  const [picked, setPicked] = useState<PickedCustomer | null>(null);
  const [full, setFull] = useState<Customer | null>(null);
  const [done, setDone] = useState<Payment | null>(null);
  const { data: recent, loading, reload } = useApi<Payment[]>("/api/payments?limit=30");

  useEffect(() => {
    setFull(null);
    if (picked) api.get<Customer>(`/api/customers/${picked.id}`).then(setFull).catch(() => {});
  }, [picked]);

  return (
    <div className="space-y-4">
      <PageTitle title="Jama" hi="पैसे जमा" />
      {done && (
        <div className="flex items-start gap-3 rounded-xl border border-brand-200 bg-brand-50 p-3 text-brand-900">
          <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0" />
          <div>
            <b>{inr(done.amount)}</b> jama saved for <b>{done.customer_name}</b>.
            {done.balance_after !== null && <> New {Number(done.balance_after) >= 0 ? "baaki" : "advance"}: <b>{inr(Math.abs(Number(done.balance_after)))}</b></>}
          </div>
        </div>
      )}
      <Card className="space-y-3">
        <CustomerPicker key={done?.id ?? 0} value={picked} onChange={(c) => { setPicked(c); setDone(null); }} autoFocus />
        {picked && (full ? (
          <PaymentForm customer={full} onSaved={(p) => { setDone(p); setPicked(null); reload(); }} />
        ) : <Spinner />)}
      </Card>

      <section>
        <h2 className="mb-2 font-semibold text-stone-600">Recent Jama / हाल में जमा</h2>
        {loading && !recent ? <Spinner /> : !recent?.length ? <Empty>No payments yet</Empty> : (
          <Card className="divide-y divide-stone-100 p-0">
            {recent.map((p) => (
              <Link key={p.id} href={`/customers/${p.customer_id}`} className="flex items-center justify-between px-4 py-3 active:bg-stone-50">
                <div>
                  <div className="font-semibold">{p.customer_name} {p.status === "void" && <Badge tone="red">Cancelled</Badge>}</div>
                  <div className="text-sm text-stone-500">{fmtDate(p.payment_date)} · {p.mode.toUpperCase()}{p.note ? ` · ${p.note}` : ""}</div>
                </div>
                <div className={cn("tabular font-bold text-brand-700", p.status === "void" && "text-stone-400 line-through")}>{inr(p.amount)}</div>
              </Link>
            ))}
          </Card>
        )}
      </section>
    </div>
  );
}
