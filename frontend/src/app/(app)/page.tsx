"use client";
import Link from "next/link";
import { useState } from "react";
import { ArrowDownLeft, ChevronRight, IndianRupee, Plus, ReceiptText } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { dayLabel, fmtTime, inr } from "@/lib/format";
import { PeriodPicker, PRESETS, periodText, type Period } from "@/components/PeriodPicker";
import { Badge, buttonVariants, Card, cn, ErrorBox, Spinner } from "@/components/ui";

type Event = {
  type: "bill" | "jama"; id: number; created_at: string; customer_id: number; customer_name: string;
  amount: string; status: string; reference: string; detail: string; invoice_id?: number | null;
};
type Activity = {
  date_from: string; date_to: string;
  totals: { sales: string; bills: number; jama: string; jama_count: number; cancelled: number };
  days: { date: string; sales: string; jama: string; items: Event[] }[];
};

export default function HomePage() {
  const [period, setPeriod] = useState<Period>(PRESETS.today());
  const { data, error, loading } = useApi<Activity>(`/api/activity?date_from=${period.from}&date_to=${period.to}`);
  const single = period.from === period.to;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        <Link href="/bill/new" className={cn(buttonVariants({ size: "lg" }), "h-16 flex-col gap-0")}>
          <span className="flex items-center gap-2"><Plus className="h-5 w-5" /> New Bill</span>
          <span className="text-[13px] font-normal opacity-90">नया बिल</span>
        </Link>
        <Link href="/payments" className={cn(buttonVariants({ variant: "outline", size: "lg" }), "h-16 flex-col gap-0")}>
          <span className="flex items-center gap-2"><IndianRupee className="h-5 w-5" /> Jama</span>
          <span className="text-[13px] font-normal opacity-80">पैसे जमा</span>
        </Link>
      </div>

      <div>
        <h1 className="text-2xl font-bold">Transactions <span className="text-lg font-medium text-stone-400">/ लेन-देन</span></h1>
        <p className="text-[15px] text-stone-500">{periodText(period)}</p>
      </div>
      <PeriodPicker value={period} onChange={setPeriod} />

      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : data && (
        <>
          {/* one compact strip, not tiles: Home is about the list below */}
          <div className="tabular grid grid-cols-3 divide-x divide-stone-200 rounded-2xl bg-stone-900 py-3 text-center text-white">
            <div><div className="text-[12px] uppercase tracking-wide text-stone-400">Sales</div><div className="text-lg font-bold">{inr(data.totals.sales)}</div></div>
            <div><div className="text-[12px] uppercase tracking-wide text-stone-400">Jama</div><div className="text-lg font-bold text-emerald-300">{inr(data.totals.jama)}</div></div>
            <div><div className="text-[12px] uppercase tracking-wide text-stone-400">Bills</div><div className="text-lg font-bold">{data.totals.bills}</div></div>
          </div>

          {data.days.length === 0 ? (
            <div className="rounded-2xl border-2 border-dashed border-stone-200 p-8 text-center text-stone-500">
              <p>No bills or Jama {single ? "on this day" : "in this period"}.</p>
              {period.key === "today" && <Link href="/bill/new" className={cn(buttonVariants({ size: "sm" }), "mt-3")}><Plus className="h-4 w-4" /> Make first bill of the day</Link>}
            </div>
          ) : data.days.map((day) => (
            <section key={day.date}>
              <div className="sticky top-14 z-10 -mx-4 flex items-baseline justify-between bg-cream/95 px-4 py-2 backdrop-blur md:top-0">
                <h2 className="font-bold">{dayLabel(day.date)}</h2>
                <span className="tabular text-[13px] text-stone-500">Sales <b className="text-stone-800">{inr(day.sales)}</b> · Jama <b className="text-emerald-700">{inr(day.jama)}</b></span>
              </div>
              <Card className="divide-y divide-stone-100 p-0">
                {day.items.map((e) => <EventRow key={`${e.type}-${e.id}`} e={e} />)}
              </Card>
            </section>
          ))}
        </>
      )}

      <Link href="/reports" className="flex items-center justify-between rounded-2xl bg-white px-4 py-3 text-[15px] ring-1 ring-stone-200">
        <span>Total baaki, advance & sales summary</span>
        <span className="flex items-center font-semibold text-brand-700">Reports <ChevronRight className="h-4 w-4" /></span>
      </Link>
    </div>
  );
}

function EventRow({ e }: { e: Event }) {
  const isBill = e.type === "bill";
  const off = e.status === "cancelled" || e.status === "void";
  const href = isBill ? `/invoices/${e.id}` : `/customers/${e.customer_id}`;
  return (
    <Link href={href} className="flex items-center gap-3 px-3 py-3 active:bg-stone-50">
      <span className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-full",
        isBill ? "bg-stone-100 text-stone-700" : "bg-emerald-50 text-emerald-700")}>
        {isBill ? <ReceiptText className="h-5 w-5" /> : <ArrowDownLeft className="h-5 w-5" />}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate font-semibold">{e.customer_name}</span>
          {off && <Badge tone="red">{isBill ? "Cancelled" : "Void"}</Badge>}
        </div>
        <div className="truncate text-[13px] text-stone-500">
          {isBill ? `Bill · ${e.detail}` : `Jama · ${e.reference}${e.detail ? ` · ${e.detail}` : ""}`}
        </div>
      </div>
      <div className="shrink-0 text-right">
        <div className={cn("tabular font-bold", off ? "text-stone-400 line-through" : isBill ? "text-stone-900" : "text-emerald-700")}>
          {isBill ? "" : "+"}{inr(e.amount)}
        </div>
        <div className="text-[12px] text-stone-400">{fmtTime(e.created_at)}</div>
      </div>
    </Link>
  );
}
