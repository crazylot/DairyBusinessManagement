"use client";
import Link from "next/link";
import { ChevronRight, IndianRupee, Plus } from "lucide-react";
import { useApi } from "@/lib/hooks";
import type { InvoiceSummary } from "@/lib/api";
import { fmtDate, inr } from "@/lib/format";
import { InvoiceRow } from "@/components/InvoiceRow";
import { buttonVariants, Card, cn, Empty, ErrorBox, Spinner } from "@/components/ui";

type Dashboard = {
  date: string; today_sales: string; today_invoices: number; today_payments: string; month_sales: string;
  month_invoices: number; month_payments: string; total_outstanding: string; total_advance: string;
  pending_customers: { id: number; name: string; phone: string | null; balance: string; last_activity: string | null }[];
  recent_invoices: InvoiceSummary[];
};

function Stat({ label, hi, value, sub, tone = "default" }: { label: string; hi: string; value: string; sub?: string; tone?: "default" | "red" | "green" }) {
  return (
    <Card className="p-3.5">
      <div className="text-[13px] font-medium text-stone-500">{label} <span className="text-stone-400">/ {hi}</span></div>
      <div className={cn("tabular mt-1 text-2xl font-bold", tone === "red" && "text-red-700", tone === "green" && "text-brand-700")}>{value}</div>
      {sub && <div className="text-[13px] text-stone-500">{sub}</div>}
    </Card>
  );
}

export default function HomePage() {
  const { data, error, loading } = useApi<Dashboard>("/api/dashboard");

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3">
        <Link href="/bill/new" className={cn(buttonVariants({ size: "lg" }), "h-20 flex-col gap-0 text-lg")}>
          <span className="flex items-center gap-2"><Plus className="h-6 w-6" /> New Bill</span>
          <span className="text-sm font-normal opacity-90">नया बिल बनाएं</span>
        </Link>
        <Link href="/payments" className={cn(buttonVariants({ variant: "outline", size: "lg" }), "h-20 flex-col gap-0 text-lg")}>
          <span className="flex items-center gap-2"><IndianRupee className="h-6 w-6" /> Jama</span>
          <span className="text-sm font-normal opacity-80">पैसे जमा करें</span>
        </Link>
      </div>

      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : data && (
        <>
          <div>
            <h2 className="mb-2 font-semibold text-stone-600">Today / आज · {fmtDate(data.date)}</h2>
            <div className="grid grid-cols-2 gap-3">
              <Stat label="Sales" hi="बिक्री" value={inr(data.today_sales)} sub={`${data.today_invoices} bills`} />
              <Stat label="Jama received" hi="जमा" value={inr(data.today_payments)} tone="green" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Stat label="Total Baaki" hi="कुल बाकी" value={inr(data.total_outstanding)} tone="red"
              sub={Number(data.total_advance) > 0 ? `Advance ${inr(data.total_advance)}` : "all customers"} />
            <Stat label="This month" hi="इस महीने" value={inr(data.month_sales)} sub={`${data.month_invoices} bills · Jama ${inr(data.month_payments)}`} />
          </div>

          <section>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-semibold text-stone-600">Pending payments / बाकी पैसे</h2>
              <Link href="/reports?kind=customer-outstanding" className="text-sm font-semibold text-brand-700">See all</Link>
            </div>
            {data.pending_customers.length === 0 ? <Empty>No pending payments 🎉</Empty> : (
              <Card className="divide-y divide-stone-100 p-0">
                {data.pending_customers.map((c) => (
                  <Link key={c.id} href={`/customers/${c.id}`} className="flex items-center justify-between px-4 py-3 active:bg-stone-50">
                    <div>
                      <div className="font-semibold">{c.name}</div>
                      <div className="text-[13px] text-stone-500">Last: {fmtDate(c.last_activity)}</div>
                    </div>
                    <div className="flex items-center gap-1">
                      <span className="tabular font-bold text-red-700">{inr(c.balance)}</span>
                      <ChevronRight className="h-5 w-5 text-stone-300" />
                    </div>
                  </Link>
                ))}
              </Card>
            )}
          </section>

          <section>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-semibold text-stone-600">Recent bills / हाल के बिल</h2>
              <Link href="/invoices" className="text-sm font-semibold text-brand-700">See all</Link>
            </div>
            {data.recent_invoices.length === 0 ? <Empty>No bills yet. Tap “New Bill” to create the first one.</Empty> : (
              <Card className="divide-y divide-stone-100 p-0">
                {data.recent_invoices.map((i) => <InvoiceRow key={i.id} inv={i} />)}
              </Card>
            )}
          </section>
        </>
      )}
    </div>
  );
}
