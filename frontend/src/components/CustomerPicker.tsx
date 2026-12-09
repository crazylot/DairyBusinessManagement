"use client";
import { useEffect, useState } from "react";
import { Search, UserPlus, X } from "lucide-react";
import { api, type Customer } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { inr } from "@/lib/format";
import { Button, Card, cn, ErrorBox, Field, Input, Sheet } from "@/components/ui";

export type PickedCustomer = { id: number; name: string; phone: string | null };

export function CustomerPicker({ value, onChange, autoFocus, suggestions = [], initialQuery = "" }: {
  value: PickedCustomer | null;
  onChange: (c: PickedCustomer | null) => void;
  autoFocus?: boolean;
  suggestions?: PickedCustomer[];
  initialQuery?: string;
}) {
  const [q, setQ] = useState(initialQuery);
  const dq = useDebounced(q, 200);
  const [results, setResults] = useState<Customer[]>([]);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    if (value || !dq.trim()) { setResults([]); return; }
    let alive = true;
    api.get<Customer[]>(`/api/customers?q=${encodeURIComponent(dq.trim())}`).then((r) => alive && setResults(r.slice(0, 8))).catch(() => {});
    return () => { alive = false; };
  }, [dq, value]);

  if (value) {
    return (
      <div className="flex items-center justify-between rounded-xl border-2 border-brand-200 bg-brand-50 px-3 py-2">
        <div>
          <div className="text-lg font-bold text-brand-900">{value.name}</div>
          {value.phone && <div className="text-sm text-stone-500">{value.phone}</div>}
        </div>
        <Button variant="ghost" size="sm" onClick={() => { onChange(null); setQ(""); }}><X className="h-4 w-4" /> Change</Button>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {suggestions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <span className="self-center text-sm text-stone-500">Did you mean:</span>
          {suggestions.map((s) => (
            <button key={s.id} type="button" onClick={() => onChange(s)}
              className="rounded-full border-2 border-brand-200 bg-white px-3 py-1.5 font-semibold text-brand-800 active:bg-brand-50">{s.name}</button>
          ))}
        </div>
      )}
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-stone-400" />
        <Input className="pl-10" placeholder="Search customer name or phone / ग्राहक खोजें" value={q} autoFocus={autoFocus}
          onChange={(e) => setQ(e.target.value)} />
      </div>
      {results.length > 0 && (
        <Card className="divide-y divide-stone-100 p-0">
          {results.map((c) => (
            <button key={c.id} type="button" onClick={() => onChange(c)} className="flex w-full items-center justify-between px-4 py-3 text-left active:bg-stone-50">
              <span><span className="font-semibold">{c.name}</span> {c.phone && <span className="text-sm text-stone-500">· {c.phone}</span>}</span>
              <span className={cn("tabular text-sm font-semibold", Number(c.balance) > 0 ? "text-red-700" : "text-stone-500")}>{inr(c.balance)}</span>
            </button>
          ))}
        </Card>
      )}
      <Button type="button" variant="soft" size="sm" onClick={() => setAdding(true)}>
        <UserPlus className="h-4 w-4" /> Add new customer{q.trim() ? ` “${q.trim()}”` : ""}
      </Button>
      <CustomerForm open={adding} onClose={() => setAdding(false)} initialName={q.trim()}
        onSaved={(c) => { setAdding(false); onChange(c); }} />
    </div>
  );
}

export function CustomerForm({ open, onClose, onSaved, initialName = "", customer }: {
  open: boolean; onClose: () => void; onSaved: (c: Customer) => void; initialName?: string; customer?: Customer | null;
}) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const [opening, setOpening] = useState("");
  const [notes, setNotes] = useState("");
  const [active, setActive] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(customer?.name ?? initialName);
    setPhone(customer?.phone ?? "");
    setAddress(customer?.address ?? "");
    setOpening("");
    setNotes(customer?.notes ?? "");
    setActive(customer?.is_active ?? true);
    setError(null);
  }, [open, customer, initialName]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const body = { name, phone: phone || null, address: address || null, is_active: active, notes: notes.trim() || null };
      const c = customer
        ? await api.put<Customer>(`/api/customers/${customer.id}`, body)
        : await api.post<Customer>("/api/customers", { ...body, opening_balance: opening || "0" });
      onSaved(c);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Sheet open={open} onClose={onClose} title={customer ? "Edit customer / ग्राहक बदलें" : "New customer / नया ग्राहक"}>
      <form onSubmit={save} className="space-y-3">
        <Field label="Name / नाम *"><Input value={name} onChange={(e) => setName(e.target.value)} required autoFocus /></Field>
        <Field label="Phone (WhatsApp) / फ़ोन"><Input type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="98xxxxxxxx" /></Field>
        <Field label="Address / पता"><Input value={address} onChange={(e) => setAddress(e.target.value)} /></Field>
        <Field label="Notes / नोट" hint="e.g. pays every Sunday, delivery time">
          <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
        {customer && (
          <label className="flex items-start gap-3 rounded-xl bg-stone-50 p-3">
            <input type="checkbox" className="mt-1 h-5 w-5 accent-brand-700" checked={active} onChange={(e) => setActive(e.target.checked)} />
            <span><b>Active customer</b><br /><span className="text-[14px] text-stone-500">Untick to hide from search and billing. Their khata and bills stay saved.</span></span>
          </label>
        )}
        {!customer && (
          <Field label="Old baaki (optional) / पुराना बाकी" hint="Amount the customer already owes you. Leave empty if none.">
            <Input inputMode="decimal" value={opening} onChange={(e) => setOpening(e.target.value.replace(/[^\d.-]/g, ""))} placeholder="0" />
          </Field>
        )}
        <ErrorBox message={error} />
        <div className="flex gap-2 pt-1">
          <Button type="button" variant="outline" className="flex-1" onClick={onClose}>Cancel</Button>
          <Button type="submit" className="flex-1" loading={saving}>Save</Button>
        </div>
      </form>
    </Sheet>
  );
}
