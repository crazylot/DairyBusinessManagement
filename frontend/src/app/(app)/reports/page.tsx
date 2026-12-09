"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Download, FileSpreadsheet, TrendingUp } from "lucide-react";
import { downloadReport, useApi } from "@/lib/hooks";
import { fmtDate, inr } from "@/lib/format";
import { PageTitle } from "@/components/AppShell";
import { PeriodPicker, PRESETS, periodText, type Period } from "@/components/PeriodPicker";
import { Button, Card, cn, Empty, ErrorBox, Spinner } from "@/components/ui";

type BalRow = { customer_id: number; customer: string; phone: string; balance: string | number; last_activity: string };
type Summary = {
  date_from: string; date_to: string;
  period: { sales: string; jama: string; bills: number; days: number; selling_days: number; avg_daily_sales: string; best_day: { date: string; sales: string } | null };
  balances: { receivable: string; receivable_customers: number; advance: string; advance_customers: number; net: string };
  daily: { date: string; bills: number; sales: string; jama: string }[];
  top_pending: BalRow[]; advances: BalRow[];
};
type Report = {
  title: string; kind: string; date_from: string; date_to: string;
  columns: { key: string; label: string }[]; rows: Record<string, string | number>[]; totals: Record<string, string | number>;
};

const DETAIL = [
  ["sales", "Daily sales"], ["customer-outstanding", "Baaki list"], ["customer-advance", "Advance list"],
  ["customer-sales", "Customer-wise"], ["product-sales", "Product-wise"], ["payments", "Jama list"],
] as const;
const MONEY_KEYS = new Set(["sales", "collected", "purchases", "payments", "balance", "amount", "avg_rate"]);
const RIGHT = (k: string) => MONEY_KEYS.has(k) || k === "bills" || k === "quantity";

export default function ReportsPage() {
  const [period, setPeriod] = useState<Period>(PRESETS.m1());
  const [kind, setKind] = useState<string>("sales");
  useEffect(() => {
    const k = new URLSearchParams(window.location.search).get("kind");
    if (k && DETAIL.some(([x]) => x === k)) setKind(k);
  }, []);

  const qs = `date_from=${period.from}&date_to=${period.to}`;
  const { data: s, error, loading } = useApi<Summary>(`/api/reports/summary?${qs}`);

  return (
    <div className="space-y-5">
      <PageTitle title="Reports" hi="रिपोर्ट" />
      <PeriodPicker value={period} onChange={setPeriod} chips={["today", "week", "m1", "m2", "m3", "custom"]} />
      <ErrorBox message={error} />
      {loading && !s ? <Spinner /> : s && (
        <>
          <SalesBlock s={s} period={period} />
          <BalanceBlock s={s} onSeeAll={(k) => { setKind(k); document.getElementById("detail")?.scrollIntoView({ behavior: "smooth" }); }} />
        </>
      )}
      <DetailBlock kind={kind} setKind={setKind} qs={qs} />
    </div>
  );
}

/* ---------- 1. Sales in the selected period ---------- */
function SalesBlock({ s, period }: { s: Summary; period: Period }) {
  const p = s.period;
  const days = s.daily.filter((d) => d.bills > 0 || Number(d.jama) > 0);
  const max = Math.max(1, ...days.map((d) => Number(d.sales)));
  return (
    <section aria-labelledby="sales-h">
      <h2 id="sales-h" className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wide text-stone-500">
        <TrendingUp className="h-4 w-4" /> 1 · Sales / बिक्री <span className="font-normal normal-case tracking-normal">({periodText(period)})</span>
      </h2>
      <Card className="p-0">
        <div className="p-4">
          <div className="text-[13px] text-stone-500">Total sales</div>
          <div className="tabular text-4xl font-bold">{inr(p.sales)}</div>
          <div className="tabular mt-3 grid grid-cols-3 gap-2 text-center">
            <Mini label="Bills" value={String(p.bills)} />
            <Mini label="Avg / day" value={inr(p.avg_daily_sales)} />
            <Mini label="Jama received" value={inr(p.jama)} />
          </div>
          {p.best_day && <p className="mt-2 text-[13px] text-stone-500">Best day: <b className="text-stone-700">{fmtDate(p.best_day.date)}</b> ({inr(p.best_day.sales)})</p>}
        </div>
        <div className="border-t border-stone-100 px-4 pb-3 pt-3">
          <div className="mb-1 flex justify-between text-[12px] font-semibold uppercase tracking-wide text-stone-400">
            <span>Daily sales</span><span>Bills · Jama</span>
          </div>
          {days.length === 0 ? <p className="py-4 text-center text-stone-500">No sales in this period</p> : (
            <ul className="max-h-[22rem] space-y-0.5 overflow-y-auto">
              {days.map((d) => {
                const w = (Number(d.sales) / max) * 100;
                return (
                  <li key={d.date} className="grid grid-cols-[4.5rem_1fr_auto] items-center gap-2 rounded-lg px-1 py-1.5 hover:bg-stone-50"
                    title={`${fmtDate(d.date)}: sales ${inr(d.sales)}, ${d.bills} bills, jama ${inr(d.jama)}`}>
                    <span className="text-[13px] text-stone-500">{new Date(d.date + "T00:00:00").toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}</span>
                    <div className="flex items-center gap-2">
                      {/* single-series bar: one hue, square at the baseline, 4px rounded data end */}
                      <div className="h-3 rounded-r bg-brand-500" style={{ width: `${Math.max(w, Number(d.sales) > 0 ? 2 : 0)}%` }} />
                      <span className="tabular whitespace-nowrap text-[14px] font-semibold text-stone-800">{inr(d.sales)}</span>
                    </div>
                    <span className="tabular whitespace-nowrap text-right text-[12px] text-stone-500">{d.bills} · {inr(d.jama)}</span>
                  </li>
                );
              })}
            </ul>
          )}
          {days.length < s.daily.length && days.length > 0 && <p className="mt-1 text-[12px] text-stone-400">Days with no bills or Jama are hidden.</p>}
        </div>
      </Card>
    </section>
  );
}

function Mini({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl bg-stone-50 py-2"><div className="text-[12px] text-stone-500">{label}</div><div className="font-bold">{value}</div></div>;
}

/* ---------- 2 & 3. Balances: kept as two separate, clearly labelled buckets ---------- */
function BalanceBlock({ s, onSeeAll }: { s: Summary; onSeeAll: (kind: string) => void }) {
  const b = s.balances;
  return (
    <section aria-labelledby="bal-h">
      <h2 id="bal-h" className="mb-2 text-sm font-bold uppercase tracking-wide text-stone-500">
        Balances as of today <span className="font-normal normal-case tracking-normal">(not affected by the period)</span>
      </h2>
      <div className="grid gap-3 sm:grid-cols-2">
        <BalanceCard tone="red" icon={<ArrowDownLeft className="h-5 w-5" />} n="2" title="To receive from customers" hi="लेना है (बाकी)"
          amount={b.receivable} count={b.receivable_customers} rows={s.top_pending} empty="Nobody owes you money 🎉"
          help="Customers have taken goods but not paid yet." onSeeAll={() => onSeeAll("customer-outstanding")} />
        <BalanceCard tone="blue" icon={<ArrowUpRight className="h-5 w-5" />} n="3" title="Advance we hold for customers" hi="एडवांस (हमें देना है)"
          amount={b.advance} count={b.advance_customers} rows={s.advances} empty="No customer has paid in advance"
          help="Customers paid more than their bills. Adjusted in their next bills." onSeeAll={() => onSeeAll("customer-advance")} />
      </div>
      <p className="tabular mt-2 px-1 text-[14px] text-stone-600">
        {Number(b.net) >= 0
          ? <>Net to receive (baaki − advance): <b className="text-stone-900">{inr(b.net)}</b></>
          : <>Net: you hold <b className="text-stone-900">{inr(String(-Number(b.net)))}</b> more in advance than customers owe you.</>}
      </p>
    </section>
  );
}

function BalanceCard({ tone, icon, n, title, hi, amount, count, rows, empty, help, onSeeAll }: {
  tone: "red" | "blue"; icon: React.ReactNode; n: string; title: string; hi: string; amount: string; count: number;
  rows: BalRow[]; empty: string; help: string; onSeeAll: () => void;
}) {
  const t = tone === "red"
    ? { ring: "ring-red-200", head: "bg-red-50", ink: "text-red-700", chip: "bg-red-100 text-red-700" }
    : { ring: "ring-sky-200", head: "bg-sky-50", ink: "text-sky-800", chip: "bg-sky-100 text-sky-800" };
  return (
    <div className={cn("overflow-hidden rounded-2xl bg-white ring-1", t.ring)}>
      <div className={cn("p-4", t.head)}>
        <div className="flex items-center gap-2 font-semibold">
          <span className={cn("flex h-8 w-8 items-center justify-center rounded-full", t.chip)}>{icon}</span>
          <span>{n} · {title}</span>
        </div>
        <div className="mt-0.5 pl-10 text-[13px] text-stone-500">{hi}</div>
        <div className={cn("tabular mt-2 text-3xl font-bold", t.ink)}>{inr(amount)}</div>
        <div className="text-[13px] text-stone-600">{count} customer{count === 1 ? "" : "s"} · {help}</div>
      </div>
      {rows.length === 0 ? <p className="p-4 text-center text-[15px] text-stone-500">{empty}</p> : (
        <ul className="divide-y divide-stone-100">
          {rows.map((r) => (
            <li key={r.customer_id}>
              <Link href={`/customers/${r.customer_id}`} className="flex justify-between px-4 py-2.5 active:bg-stone-50">
                <span className="truncate">{r.customer}</span>
                <span className="tabular font-semibold">{inr(String(r.balance))}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {count > 0 && <button onClick={onSeeAll} className={cn("w-full border-t border-stone-100 py-2.5 text-[15px] font-semibold", t.ink)}>See full list ({count}) ↓</button>}
    </div>
  );
}

/* ---------- Detailed tables with export ---------- */
function DetailBlock({ kind, setKind, qs }: { kind: string; setKind: (k: string) => void; qs: string }) {
  const [err, setErr] = useState<string | null>(null);
  const { data, error, loading } = useApi<Report>(`/api/reports/${kind}?${qs}&group=day`);
  const fmt = (k: string, v: string | number | undefined) => (v === undefined || v === "" ? "" : MONEY_KEYS.has(k) ? inr(String(v)) : String(v));
  const balanceOnly = kind === "customer-outstanding" || kind === "customer-advance";

  async function exportAs(format: "csv" | "xlsx") {
    setErr(null);
    try { await downloadReport(`/api/reports/${kind}?${qs}&format=${format}`, `${kind}.${format}`); }
    catch (e) { setErr((e as Error).message); }
  }

  return (
    <section id="detail" className="scroll-mt-16">
      <h2 className="mb-2 text-sm font-bold uppercase tracking-wide text-stone-500">Detailed reports & export</h2>
      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-2">
        {DETAIL.map(([k, l]) => (
          <button key={k} onClick={() => setKind(k)}
            className={cn("shrink-0 rounded-lg px-3 py-2 text-[14px] font-semibold", kind === k ? "bg-brand-700 text-white" : "bg-white text-stone-600 ring-1 ring-stone-200")}>{l}</button>
        ))}
      </div>
      {balanceOnly && <p className="mb-2 text-[13px] text-stone-500">Shows balances as of today (period does not apply).</p>}
      <div className="mb-2 grid grid-cols-2 gap-2">
        <Button variant="outline" size="sm" onClick={() => exportAs("xlsx")}><FileSpreadsheet className="h-4 w-4" /> Excel</Button>
        <Button variant="outline" size="sm" onClick={() => exportAs("csv")}><Download className="h-4 w-4" /> CSV</Button>
      </div>
      <ErrorBox message={error || err} />
      {loading && !data ? <Spinner /> : data && (data.rows.length === 0 ? <Empty>No data</Empty> : (
        <Card className="overflow-x-auto p-0">
          <table className="tabular w-full text-[14px]">
            <thead className="bg-stone-100 text-left text-stone-600">
              <tr>{data.columns.map((c) => <th key={c.key} className={cn("whitespace-nowrap px-2.5 py-2.5 font-semibold", RIGHT(c.key) && "text-right")}>{c.label}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {data.rows.map((r, i) => (
                <tr key={i}>{data.columns.map((c) => (
                  <td key={c.key} className={cn("whitespace-nowrap px-2.5 py-2.5", RIGHT(c.key) && "text-right", c.key === "balance" && "font-bold")}>{fmt(c.key, r[c.key])}</td>
                ))}</tr>
              ))}
            </tbody>
            <tfoot className="border-t-2 border-stone-200 font-bold">
              <tr>{data.columns.map((c) => <td key={c.key} className={cn("whitespace-nowrap px-2.5 py-2.5", RIGHT(c.key) && "text-right")}>{fmt(c.key, data.totals[c.key])}</td>)}</tr>
            </tfoot>
          </table>
        </Card>
      ))}
    </section>
  );
}
