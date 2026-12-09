"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { IndianRupee, MessageCircle, Pencil, Phone, Plus, Tag } from "lucide-react";
import { api, type Customer, type LedgerRow, type Payment } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtDate, inr, unitLabel, waLink } from "@/lib/format";
import { CustomerForm } from "@/components/CustomerPicker";
import { PaymentSheet } from "@/components/PaymentSheet";
import { Badge, Button, buttonVariants, Card, cn, Empty, ErrorBox, Field, Input, Sheet, Spinner } from "@/components/ui";

type LedgerOut = { customer: Customer; entries: LedgerRow[] };
type RateRow = { product_id: number; product_name: string; product_name_hi: string | null; unit: string; default_rate: string; customer_rate: string | null };

const TYPE_LABEL: Record<string, { label: string; tone: "neutral" | "green" | "red" | "amber" }> = {
  invoice: { label: "Bill", tone: "neutral" },
  payment: { label: "Jama", tone: "green" },
  invoice_reversal: { label: "Bill cancelled", tone: "amber" },
  payment_reversal: { label: "Jama cancelled", tone: "red" },
  opening_balance: { label: "Old baaki", tone: "neutral" },
};

export default function CustomerPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, error, loading, reload } = useApi<LedgerOut>(`/api/customers/${id}/ledger`);
  const [editing, setEditing] = useState(false);
  const [paying, setPaying] = useState(false);
  const [rates, setRates] = useState(false);
  const [voidRow, setVoidRow] = useState<LedgerRow | null>(null);

  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBox message={error || "Not found"} />;
  const c = data.customer;
  const bal = Number(c.balance);
  const remind = `Namaste ${c.name} ji,\n\nAapka dairy ka baaki ${inr(c.balance)} hai. Kripya jald jama karein.\n\nDhanyavaad!`;

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h1 className="truncate text-2xl font-bold">{c.name}</h1>
            <div className="text-stone-500">{c.phone || "No phone"}{c.address ? ` · ${c.address}` : ""}</div>
            {!c.is_active && <Badge tone="red" className="mt-1">Deactivated</Badge>}
          </div>
          <Button variant="ghost" size="icon" aria-label="Edit customer" onClick={() => setEditing(true)}><Pencil className="h-5 w-5" /></Button>
        </div>
        <div className={cn("mt-4 rounded-xl p-4 text-center", bal > 0 ? "bg-red-50" : "bg-brand-50")}>
          <div className="text-sm font-medium text-stone-600">{bal > 0 ? "Baaki / बाकी" : bal < 0 ? "Advance / अग्रिम" : "All clear / हिसाब साफ़"}</div>
          <div className={cn("tabular text-4xl font-bold", bal > 0 ? "text-red-700" : "text-brand-700")}>{inr(Math.abs(bal))}</div>
          <div className="tabular mt-1 text-sm text-stone-500">Total bills {inr(c.total_purchases)} · Total jama {inr(c.total_payments)}</div>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2">
          <Link href="/bill/new" className={buttonVariants()}><Plus className="h-5 w-5" /> New Bill</Link>
          <Button variant="outline" onClick={() => setPaying(true)}><IndianRupee className="h-5 w-5" /> Add Jama</Button>
          {c.phone && <a href={`tel:${c.phone}`} className={buttonVariants({ variant: "ghost", size: "sm" })}><Phone className="h-4 w-4" /> Call</a>}
          {c.phone && bal > 0 && <a href={waLink(c.phone, remind)} target="_blank" rel="noopener" className={buttonVariants({ variant: "ghost", size: "sm" })}><MessageCircle className="h-4 w-4" /> Remind</a>}
          <Button variant="ghost" size="sm" onClick={() => setRates(true)}><Tag className="h-4 w-4" /> Special rates</Button>
        </div>
      </Card>

      <section>
        <h2 className="mb-2 font-semibold text-stone-600">Khata / Ledger (hisaab)</h2>
        {data.entries.length === 0 ? <Empty>No entries yet</Empty> : (
          <Card className="divide-y divide-stone-100 p-0">
            {[...data.entries].reverse().map((e) => {
              const t = TYPE_LABEL[e.entry_type] ?? { label: e.entry_type, tone: "neutral" as const };
              const debit = Number(e.debit) > 0;
              const canVoid = e.entry_type === "payment" && e.payment_id;
              const body = (
                <div className="flex items-start justify-between gap-3 px-4 py-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2"><Badge tone={t.tone}>{t.label}</Badge><span className="text-sm text-stone-500">{fmtDate(e.entry_date)}</span></div>
                    <div className="mt-1 text-[15px] text-stone-700">{e.description}</div>
                  </div>
                  <div className="shrink-0 text-right">
                    <div className={cn("tabular font-bold", debit ? "text-stone-900" : "text-brand-700")}>{debit ? "+" : "−"}{inr(debit ? e.debit : e.credit)}</div>
                    <div className="tabular text-[12px] text-stone-500">Bal {inr(e.running_balance)}</div>
                  </div>
                </div>
              );
              if (e.invoice_id && e.entry_type !== "payment") return <Link key={e.id} href={`/invoices/${e.invoice_id}`} className="block active:bg-stone-50">{body}</Link>;
              if (canVoid) return <button key={e.id} className="block w-full text-left active:bg-stone-50" onClick={() => setVoidRow(e)}>{body}</button>;
              return <div key={e.id}>{body}</div>;
            })}
          </Card>
        )}
        <p className="mt-2 px-1 text-sm text-stone-500">Tap a bill to open it. Tap a Jama entry to cancel it if it was entered by mistake.</p>
      </section>

      <CustomerForm open={editing} onClose={() => setEditing(false)} customer={c} onSaved={() => { setEditing(false); reload(); }} />
      <DeactivateToggle customer={c} onDone={reload} />
      <PaymentSheet open={paying} onClose={() => setPaying(false)} customer={c} onSaved={() => { setPaying(false); reload(); }} />
      <RatesSheet open={rates} onClose={() => setRates(false)} customerId={c.id} />
      <VoidSheet row={voidRow} onClose={() => setVoidRow(null)} onDone={() => { setVoidRow(null); reload(); }} />
    </div>
  );
}

function DeactivateToggle({ customer, onDone }: { customer: Customer; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  async function toggle() {
    if (customer.is_active && !confirm(`Deactivate ${customer.name}? Their records stay safe; they just won't show in search.`)) return;
    setBusy(true);
    try {
      await api.put(`/api/customers/${customer.id}`, { name: customer.name, phone: customer.phone, address: customer.address, notes: customer.notes, is_active: !customer.is_active });
      onDone();
    } finally { setBusy(false); }
  }
  return (
    <Button variant="ghost" size="sm" className="w-full text-stone-500" loading={busy} onClick={toggle}>
      {customer.is_active ? "Deactivate customer" : "Re-activate customer"}
    </Button>
  );
}

function RatesSheet({ open, onClose, customerId }: { open: boolean; onClose: () => void; customerId: number }) {
  const [rows, setRows] = useState<RateRow[] | null>(null);
  const [edit, setEdit] = useState<Record<number, string>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    api.get<RateRow[]>(`/api/customers/${customerId}/rates`).then((r) => {
      setRows(r);
      setEdit(Object.fromEntries(r.map((x) => [x.product_id, x.customer_rate ?? ""])));
    }).catch((e) => setError(e.message));
  }, [open, customerId]);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const body = Object.entries(edit).filter(([, v]) => v !== "").map(([pid, rate]) => ({ product_id: Number(pid), rate }));
      await api.put(`/api/customers/${customerId}/rates`, body);
      onClose();
    } catch (e) { setError((e as Error).message); } finally { setSaving(false); }
  }

  return (
    <Sheet open={open} onClose={onClose} title="Special rates / ख़ास भाव">
      <p className="mb-3 text-[15px] text-stone-500">Leave empty to use the normal rate.</p>
      {!rows ? <Spinner /> : (
        <div className="space-y-2">
          {rows.map((r) => (
            <div key={r.product_id} className="grid grid-cols-[1fr_8rem] items-center gap-2">
              <div><div className="font-semibold">{r.product_name} {r.product_name_hi && <span className="font-normal text-stone-500">/ {r.product_name_hi}</span>}</div>
                <div className="text-sm text-stone-500">Normal: {inr(r.default_rate)}/{unitLabel(r.unit)}</div></div>
              <Input inputMode="decimal" className="text-right" placeholder={r.default_rate.replace(".00", "")} value={edit[r.product_id] ?? ""}
                onChange={(e) => setEdit({ ...edit, [r.product_id]: e.target.value.replace(/[^\d.]/g, "") })} />
            </div>
          ))}
        </div>
      )}
      <div className="mt-3"><ErrorBox message={error} /></div>
      <div className="mt-4 flex gap-2">
        <Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button>
        <Button className="flex-1" loading={saving} onClick={save}>Save rates</Button>
      </div>
    </Sheet>
  );
}

function VoidSheet({ row, onClose, onDone }: { row: LedgerRow | null; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { setReason(""); setError(null); }, [row]);
  if (!row) return null;
  async function go() {
    setBusy(true);
    try { await api.post<Payment>(`/api/payments/${row!.payment_id}/void`, { reason }); onDone(); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  return (
    <Sheet open onClose={onClose} title="Cancel this Jama?">
      <p className="mb-3 text-stone-700">Jama of <b>{inr(row.credit)}</b> on {fmtDate(row.entry_date)} will be cancelled and added back to the baaki. The record is kept for history.</p>
      <Field label="Reason / कारण"><Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. entered twice" autoFocus /></Field>
      <div className="mt-3"><ErrorBox message={error} /></div>
      <div className="mt-4 flex gap-2">
        <Button variant="outline" className="flex-1" onClick={onClose}>Keep</Button>
        <Button variant="danger" className="flex-1" disabled={reason.trim().length < 2} loading={busy} onClick={go}>Cancel Jama</Button>
      </div>
    </Sheet>
  );
}
