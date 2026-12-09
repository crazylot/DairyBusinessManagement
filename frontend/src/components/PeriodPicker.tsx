"use client";
import { useState } from "react";
import { CalendarDays } from "lucide-react";
import { fmtDate, todayISO } from "@/lib/format";
import { Button, cn, Field, Input } from "@/components/ui";

export type Period = { key: string; from: string; to: string; label: string };

function iso(d: Date) {
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}
function monthsBack(n: number) {
  const d = new Date();
  d.setMonth(d.getMonth() - n);
  d.setDate(d.getDate() + 1);
  return iso(d);
}

export const PRESETS: Record<string, () => Period> = {
  today: () => ({ key: "today", from: todayISO(), to: todayISO(), label: "Today / आज" }),
  yesterday: () => {
    const y = new Date(); y.setDate(y.getDate() - 1);
    return { key: "yesterday", from: iso(y), to: iso(y), label: "Yesterday / कल" };
  },
  week: () => { const d = new Date(); d.setDate(d.getDate() - 6); return { key: "week", from: iso(d), to: todayISO(), label: "Last 7 days" }; },
  m1: () => ({ key: "m1", from: monthsBack(1), to: todayISO(), label: "Last 1 month" }),
  m2: () => ({ key: "m2", from: monthsBack(2), to: todayISO(), label: "Last 2 months" }),
  m3: () => ({ key: "m3", from: monthsBack(3), to: todayISO(), label: "Last 3 months" }),
};

const CHIPS: [string, string][] = [["today", "Today"], ["yesterday", "Yesterday"], ["week", "7 days"], ["m1", "1 Month"], ["m2", "2 Months"], ["m3", "3 Months"], ["custom", "Custom"]];

export function periodText(p: Period) {
  return p.from === p.to ? fmtDate(p.from) : `${fmtDate(p.from)} – ${fmtDate(p.to)}`;
}

export function PeriodPicker({ value, onChange, chips = CHIPS.map(([k]) => k) }: {
  value: Period; onChange: (p: Period) => void; chips?: string[];
}) {
  const [custom, setCustom] = useState(value.key === "custom");
  const [from, setFrom] = useState(value.from);
  const [to, setTo] = useState(value.to);

  return (
    <div className="space-y-2">
      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" role="tablist" aria-label="Time period">
        {CHIPS.filter(([k]) => chips.includes(k)).map(([k, l]) => {
          const active = k === "custom" ? custom : !custom && value.key === k;
          return (
            <button key={k} role="tab" aria-selected={active}
              onClick={() => {
                if (k === "custom") { setCustom(true); setFrom(value.from); setTo(value.to); return; }
                setCustom(false); onChange(PRESETS[k]());
              }}
              className={cn("shrink-0 rounded-full px-4 py-2 text-[15px] font-semibold transition",
                active ? "bg-stone-900 text-white" : "bg-white text-stone-600 ring-1 ring-stone-200")}>
              {k === "custom" && <CalendarDays className="-mt-0.5 mr-1 inline h-4 w-4" />}{l}
            </button>
          );
        })}
      </div>
      {custom && (
        <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2 rounded-2xl bg-white p-3 ring-1 ring-stone-200">
          <Field label="From"><Input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></Field>
          <Field label="To"><Input type="date" value={to} min={from} max={todayISO()} onChange={(e) => setTo(e.target.value)} /></Field>
          <Button disabled={!from || !to || from > to}
            onClick={() => onChange({ key: "custom", from, to, label: "Custom" })}>Show</Button>
        </div>
      )}
    </div>
  );
}
