"use client";
import { useEffect, useState } from "react";
import { api, newKey, type Payment } from "@/lib/api";
import { inr, todayISO } from "@/lib/format";
import { Button, ErrorBox, Field, Input, Select, Sheet } from "@/components/ui";

export function PaymentForm({ customer, onSaved, onCancel }: {
  customer: { id: number; name: string; balance?: string };
  onSaved: (p: Payment) => void;
  onCancel?: () => void;
}) {
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState(todayISO());
  const [mode, setMode] = useState("cash");
  const [note, setNote] = useState("");
  const [key, setKey] = useState(newKey()); // one key per form => double taps can't double-record
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { setAmount(""); setNote(""); setKey(newKey()); setError(null); }, [customer.id]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const p = await api.post<Payment>("/api/payments", { idempotency_key: key, customer_id: customer.id, amount, payment_date: date, mode, note: note || null });
      setKey(newKey());
      setAmount("");
      setNote("");
      onSaved(p);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  const bal = Number(customer.balance ?? 0);
  return (
    <form onSubmit={save} className="space-y-3">
      {customer.balance !== undefined && (
        <p className="text-stone-600">Current {bal >= 0 ? "baaki" : "advance"}: <b className={bal > 0 ? "text-red-700" : "text-brand-700"}>{inr(Math.abs(bal))}</b></p>
      )}
      <Field label="Amount received / जमा रकम ₹">
        <Input inputMode="decimal" className="h-14 text-right text-2xl font-bold" value={amount} autoFocus placeholder="0"
          onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))} required />
      </Field>
      {bal > 0 && (
        <button type="button" className="text-[15px] font-semibold text-brand-700" onClick={() => setAmount(String(bal))}>Full baaki {inr(bal)}</button>
      )}
      <div className="grid grid-cols-2 gap-2">
        <Field label="Mode">
          <Select value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="cash">Cash / नकद</option><option value="upi">UPI</option><option value="bank">Bank</option><option value="cheque">Cheque</option>
          </Select>
        </Field>
        <Field label="Date / तारीख"><Input type="date" value={date} max={todayISO()} onChange={(e) => setDate(e.target.value)} /></Field>
      </div>
      <Field label="Note (optional)"><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      <ErrorBox message={error} />
      <div className="flex gap-2">
        {onCancel && <Button type="button" variant="outline" className="flex-1" onClick={onCancel}>Cancel</Button>}
        <Button type="submit" size="lg" className="flex-1" loading={saving} disabled={!(Number(amount) > 0)}>Save Jama</Button>
      </div>
    </form>
  );
}

export function PaymentSheet({ open, onClose, customer, onSaved }: {
  open: boolean; onClose: () => void; customer: { id: number; name: string; balance?: string }; onSaved: (p: Payment) => void;
}) {
  return (
    <Sheet open={open} onClose={onClose} title={`Jama from ${customer.name}`}>
      <PaymentForm customer={customer} onSaved={onSaved} onCancel={onClose} />
    </Sheet>
  );
}
