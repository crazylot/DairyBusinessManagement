"use client";
import { useEffect, useState } from "react";
import { Download, FileSpreadsheet } from "lucide-react";
import { downloadReport, useApi } from "@/lib/hooks";
import { inr, todayISO } from "@/lib/format";
import { PageTitle } from "@/components/AppShell";
import { Button, Card, cn, Empty, ErrorBox, Field, Input, Select, Spinner } from "@/components/ui";

type Report = {
  title: string; kind: string; date_from: string; date_to: string;
  columns: { key: string; label: string }[]; rows: Record<string, string | number>[]; totals: Record<string, string | number>;
};

const KINDS = [
  ["sales", "Sales", "बिक्री"],
  ["customer-outstanding", "Baaki", "बाकी"],
  ["customer-sales", "Customer-wise", "ग्राहक"],
  ["product-sales", "Product-wise", "सामान"],
  ["payments", "Jama", "जमा"],
] as const;

const MONEY_KEYS = new Set(["sales", "collected", "purchases", "payments", "balance", "amount", "avg_rate"]);

function iso(d: Date) { return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); }
function presets() {
  const t = new Date();
  const monday = new Date(t); monday.setDate(t.getDate() - ((t.getDay() + 6) % 7));
  const first = new Date(t.getFullYear(), t.getMonth(), 1);
  const lastStart = new Date(t.getFullYear(), t.getMonth() - 1, 1);
  const lastEnd = new Date(t.getFullYear(), t.getMonth(), 0);
  return {
    today: [iso(t), iso(t)], week: [iso(monday), iso(t)], month: [iso(first), iso(t)], last: [iso(lastStart), iso(lastEnd)],
  } as Record<string, [string, string]>;
}

export default function ReportsPage() {
  const [kind, setKind] = useState<string>("sales");
  const [range, setRange] = useState<[string, string]>(() => presets().month);
  const [preset, setPreset] = useState("month");
  const [group, setGroup] = useState("day");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const k = new URLSearchParams(window.location.search).get("kind");
    if (k && KINDS.some(([x]) => x === k)) setKind(k);
  }, []);

  const qs = `date_from=${range[0]}&date_to=${range[1]}&group=${group}`;
  const { data, error, loading } = useApi<Report>(`/api/reports/${kind}?${qs}`);

  const fmt = (k: string, v: string | number | undefined) => (v === undefined || v === "" ? "" : MONEY_KEYS.has(k) ? inr(String(v)) : String(v));

  async function exportAs(format: "csv" | "xlsx") {
    setErr(null);
    try { await downloadReport(`/api/reports/${kind}?${qs}&format=${format}`, `${kind}_${range[0]}_${range[1]}.${format}`); }
    catch (e) { setErr((e as Error).message); }
  }

  return (
    <div className="space-y-4">
      <PageTitle title="Reports" hi="रिपोर्ट" />
      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1">
        {KINDS.map(([k, l, hi]) => (
          <button key={k} onClick={() => setKind(k)}
            className={cn("shrink-0 rounded-full px-4 py-2 text-[15px] font-semibold", kind === k ? "bg-brand-700 text-white" : "bg-white text-stone-600 ring-1 ring-stone-200")}>
            {l} <span className="opacity-70">{hi}</span>
          </button>
        ))}
      </div>

      {kind !== "customer-outstanding" && (
        <Card className="space-y-3">
          <div className="grid grid-cols-4 gap-2">
            {([["today", "Today"], ["week", "This week"], ["month", "This month"], ["last", "Last month"]] as const).map(([k, l]) => (
              <Button key={k} size="sm" variant={preset === k ? "default" : "outline"} className="px-1 text-[14px]"
                onClick={() => { setPreset(k); setRange(presets()[k]); }}>{l}</Button>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Field label="From"><Input type="date" value={range[0]} max={todayISO()} onChange={(e) => { setPreset(""); setRange([e.target.value, range[1]]); }} /></Field>
            <Field label="To"><Input type="date" value={range[1]} max={todayISO()} onChange={(e) => { setPreset(""); setRange([range[0], e.target.value]); }} /></Field>
          </div>
          {kind === "sales" && (
            <Field label="Show by">
              <Select value={group} onChange={(e) => setGroup(e.target.value)}>
                <option value="day">Day / दिन</option><option value="week">Week / हफ़्ता</option><option value="month">Month / महीना</option>
              </Select>
            </Field>
          )}
        </Card>
      )}

      <div className="grid grid-cols-2 gap-2">
        <Button variant="outline" size="sm" onClick={() => exportAs("xlsx")}><FileSpreadsheet className="h-4 w-4" /> Excel</Button>
        <Button variant="outline" size="sm" onClick={() => exportAs("csv")}><Download className="h-4 w-4" /> CSV</Button>
      </div>
      <ErrorBox message={error || err} />

      {loading && !data ? <Spinner /> : data && (data.rows.length === 0 ? <Empty>No data for this period</Empty> : (
        <Card className="overflow-x-auto p-0">
          <table className="tabular w-full text-[14px] sm:text-[15px]">
            <thead className="bg-brand-50 text-left text-stone-600">
              <tr>{data.columns.map((c) => <th key={c.key} className={cn("whitespace-nowrap px-2.5 py-2.5 font-semibold", MONEY_KEYS.has(c.key) || c.key === "bills" || c.key === "quantity" ? "text-right" : "")}>{c.label}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {data.rows.map((r, i) => (
                <tr key={i}>{data.columns.map((c) => (
                  <td key={c.key} className={cn("whitespace-nowrap px-2.5 py-2.5", MONEY_KEYS.has(c.key) || c.key === "bills" || c.key === "quantity" ? "text-right" : "", c.key === "balance" && "font-bold text-red-700")}>{fmt(c.key, r[c.key])}</td>
                ))}</tr>
              ))}
            </tbody>
            <tfoot className="border-t-2 border-stone-200 font-bold">
              <tr>{data.columns.map((c) => <td key={c.key} className={cn("whitespace-nowrap px-2.5 py-2.5", MONEY_KEYS.has(c.key) || c.key === "bills" ? "text-right" : "")}>{fmt(c.key, data.totals[c.key])}</td>)}</tr>
            </tfoot>
          </table>
        </Card>
      ))}
    </div>
  );
}
