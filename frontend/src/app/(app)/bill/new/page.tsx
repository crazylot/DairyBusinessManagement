"use client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Plus, Trash2, Wand2 } from "lucide-react";
import { api, newKey, type Customer, type Invoice, type Product, UNITS } from "@/lib/api";
import { inr, lineAmountPaise, paiseToString, toPaise, todayISO, unitLabel } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { ShareButtons } from "@/components/ShareButtons";
import { CustomerPicker, type PickedCustomer } from "@/components/CustomerPicker";
import { Badge, Button, Card, cn, ErrorBox, Field, Input, Select, Sheet, Textarea } from "@/components/ui";
import { PageTitle } from "@/components/AppShell";

type Line = {
  key: string; product_id: number | null; name_en: string; name_hi: string | null;
  quantity: string; unit: string; rate: string; rate_source: string; warnings: string[];
};
type ParseOut = {
  customer_text: string | null; customer: PickedCustomer | null; customer_suggestions: PickedCustomer[];
  items: { product_id: number | null; name_en: string; name_hi: string | null; quantity: string | null; unit: string; rate: string | null; rate_source: string; warnings: string[] }[];
  payment_amount: string; payment_mode: string; unparsed: string[]; warnings: string[];
};

const EXAMPLE = "XYZ\nMava 20kg 250 rate\nPaneer 10kg 100 rate\nDahi 30kg 100 rate\nGhee 5kg 800 rate\n9000 Jama";
const clean = (s: string) => s.replace(/[^\d.]/g, "");
/** "20.000" -> "20", "250.50" -> "250.5" for easy editing */
const tidy = (s: string) => (s.includes(".") ? s.replace(/\.?0+$/, "") : s);

export default function NewBillPage() {
  const [step, setStep] = useState<"type" | "confirm" | "done">("type");
  const [text, setText] = useState("");
  const [parsing, setParsing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // confirm-screen state
  const [customer, setCustomer] = useState<PickedCustomer | null>(null);
  const [suggestions, setSuggestions] = useState<PickedCustomer[]>([]);
  const [customerText, setCustomerText] = useState("");
  const [prevBalance, setPrevBalance] = useState<string>("0");
  const [lines, setLines] = useState<Line[]>([]);
  const [payment, setPayment] = useState("");
  const [mode, setMode] = useState("cash");
  const [date, setDate] = useState(todayISO());
  const [notes, setNotes] = useState("");
  const [remember, setRemember] = useState(true);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [idemKey, setIdemKey] = useState(newKey());
  const [saving, setSaving] = useState(false);
  const [dupWarn, setDupWarn] = useState<string | null>(null);
  const [saved, setSaved] = useState<Invoice | null>(null);

  const { data: products } = useApi<Product[]>("/api/products");

  // keep previous balance & customer-specific rates in sync with the chosen customer
  const applyCustomer = useCallback(async (c: PickedCustomer | null) => {
    setCustomer(c);
    if (!c) { setPrevBalance("0"); return; }
    try {
      const [full, rates] = await Promise.all([
        api.get<Customer>(`/api/customers/${c.id}`),
        api.get<{ product_id: number; default_rate: string; customer_rate: string | null }[]>(`/api/customers/${c.id}/rates`),
      ]);
      setPrevBalance(full.balance);
      const map = new Map(rates.map((r) => [r.product_id, r]));
      setLines((ls) => ls.map((l) => {
        if (l.product_id == null || l.rate_source === "typed" || l.rate_source === "edited") return l;
        const r = map.get(l.product_id);
        if (!r) return l;
        return r.customer_rate ? { ...l, rate: tidy(r.customer_rate), rate_source: "customer" } : { ...l, rate: tidy(r.default_rate), rate_source: "default" };
      }));
    } catch { /* balance shown as 0; server recomputes anyway */ }
  }, []);

  async function readBill() {
    setParsing(true);
    setError(null);
    try {
      const r = await api.post<ParseOut>("/api/billing/parse", { text });
      setLines(r.items.map((i) => ({
        key: newKey(), product_id: i.product_id, name_en: i.name_en, name_hi: i.name_hi, quantity: i.quantity ? tidy(i.quantity) : "",
        unit: i.unit, rate: i.rate ? tidy(i.rate) : "", rate_source: i.rate_source, warnings: i.warnings,
      })));
      setPayment(Number(r.payment_amount) > 0 ? r.payment_amount : "");
      setMode(r.payment_mode || "cash");
      setWarnings(r.warnings);
      setCustomerText(r.customer_text ?? "");
      setSuggestions(r.customer ? [] : r.customer_suggestions);
      setIdemKey(newKey());
      await applyCustomer(r.customer);
      setStep("confirm");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setParsing(false);
    }
  }

  function manual() {
    setLines([]); setPayment(""); setWarnings([]); setCustomerText(""); setSuggestions([]);
    applyCustomer(null); setIdemKey(newKey()); setStep("confirm");
  }

  const subtotal = useMemo(() => lines.reduce((s, l) => s + lineAmountPaise(l.quantity, l.rate), 0n), [lines]);
  const prev = toPaise(prevBalance);
  const pay = toPaise(payment);
  const finalBal = prev + subtotal - pay;

  // once a customer is picked, "customer not found" hints are no longer relevant
  const shownWarnings = customer ? warnings.filter((w) => !w.toLowerCase().includes("customer")) : warnings;
  const problems: string[] = [];
  if (!customer) problems.push("Select the customer");
  if (lines.length === 0 && pay === 0n) problems.push("Add at least one item");
  lines.forEach((l, i) => {
    if (!l.name_en.trim()) problems.push(`Line ${i + 1}: product missing`);
    if (!(Number(l.quantity) > 0)) problems.push(`Line ${i + 1}: quantity missing`);
    if (l.rate === "") problems.push(`Line ${i + 1}: rate missing`);
  });

  function update(key: string, patch: Partial<Line>) {
    setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch, warnings: [] } : l)));
  }

  function pickProduct(key: string, pid: string) {
    const p = products?.find((x) => String(x.id) === pid);
    if (!p) return;
    update(key, { product_id: p.id, name_en: p.name_en, name_hi: p.name_hi, unit: p.unit, rate: tidy(p.default_rate), rate_source: "default" });
    if (customer) applyCustomer(customer); // re-apply customer rate for the new product
  }

  function addLine() {
    const p = products?.[0];
    setLines((ls) => [...ls, { key: newKey(), product_id: p?.id ?? null, name_en: p?.name_en ?? "", name_hi: p?.name_hi ?? null,
      quantity: "", unit: p?.unit ?? "kg", rate: p ? tidy(p.default_rate) : "", rate_source: "default", warnings: [] }]);
    if (customer) applyCustomer(customer);
  }

  async function save(force = false) {
    if (problems.length || !customer) return;
    setSaving(true);
    setError(null);
    try {
      if (!force && lines.length) {
        const d = await api.post<{ duplicate: boolean; invoice_number: string | null }>("/api/billing/duplicate-check",
          { customer_id: customer.id, subtotal: paiseToString(subtotal) });
        if (d.duplicate) { setDupWarn(d.invoice_number); setSaving(false); return; }
      }
      if (lines.length === 0) {
        // payment only -> record Jama instead of an empty bill
        await api.post("/api/payments", { idempotency_key: idemKey, customer_id: customer.id, amount: paiseToString(pay), payment_date: date, mode });
        window.location.href = `/customers/${customer.id}`;
        return;
      }
      const inv = await api.post<Invoice>("/api/invoices", {
        idempotency_key: idemKey, customer_id: customer.id, invoice_date: date, payment_amount: paiseToString(pay), payment_mode: mode,
        notes: notes || null, raw_input: text || null, remember_rates: remember,
        items: lines.map((l) => ({ product_id: l.product_id, name_en: l.name_en, name_hi: l.name_hi, quantity: l.quantity, unit: l.unit, rate: l.rate })),
      });
      setSaved(inv);
      setStep("done");
      window.scrollTo(0, 0);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  function reset() {
    setText(""); setSaved(null); setStep("type"); setCustomer(null); setLines([]); setPayment(""); setNotes(""); setDate(todayISO()); setError(null);
  }

  useEffect(() => { setError(null); }, [step]);

  // ------------------------------------------------------------ step 1: type
  if (step === "type") {
    return (
      <div className="space-y-4">
        <PageTitle title="New Bill" hi="नया बिल" />
        <Card className="space-y-3">
          <Field label="Type the bill in Hindi / English" hint="Customer name on first line, then items. Write “Jama” for payment received.">
            <Textarea rows={8} value={text} onChange={(e) => setText(e.target.value)} placeholder={EXAMPLE} autoFocus
              className="font-mono text-[17px] leading-relaxed" />
          </Field>
          <ErrorBox message={error} />
          <Button size="lg" className="w-full" onClick={readBill} disabled={!text.trim()} loading={parsing}>
            <Wand2 className="h-5 w-5" /> Check Bill / बिल देखें
          </Button>
          <div className="flex justify-between">
            <Button variant="ghost" size="sm" onClick={() => setText(EXAMPLE)}>Show example</Button>
            <Button variant="ghost" size="sm" onClick={manual}>Enter manually →</Button>
          </div>
        </Card>
        <p className="px-1 text-sm text-stone-500">
          Examples: <code>Mava 20kg 250 rate</code> · <code>Paneer 10 kilo @320</code> · <code>खोया २० किलो २५०</code> · <code>9000 Jama</code>
        </p>
      </div>
    );
  }

  // ------------------------------------------------------------ step 3: done
  if (step === "done" && saved) {
    return (
      <div className="space-y-4">
        <Card className="text-center">
          <CheckCircle2 className="mx-auto h-16 w-16 text-brand-600" />
          <h1 className="mt-2 text-2xl font-bold">Bill saved / बिल सेव हो गया</h1>
          <p className="text-stone-500">{saved.invoice_number} · {saved.customer_name}</p>
          <div className="tabular mt-4 grid grid-cols-3 gap-2 text-center">
            <div><div className="text-sm text-stone-500">Bill</div><div className="text-lg font-bold">{inr(saved.subtotal)}</div></div>
            <div><div className="text-sm text-stone-500">Jama</div><div className="text-lg font-bold text-brand-700">{inr(saved.payment_received)}</div></div>
            <div><div className="text-sm text-stone-500">{Number(saved.balance_after) < 0 ? "Advance" : "Baaki"}</div>
              <div className="text-lg font-bold text-red-700">{inr(saved.balance_after.replace("-", ""))}</div></div>
          </div>
        </Card>
        <ShareButtons inv={saved} />
        <div className="grid grid-cols-2 gap-3">
          <Button variant="outline" onClick={reset}><Plus className="h-5 w-5" /> Next bill</Button>
          <Link href={`/invoices/${saved.id}`} className="inline-flex h-12 items-center justify-center rounded-xl font-semibold text-brand-800 hover:bg-brand-50">View bill</Link>
        </div>
      </div>
    );
  }

  // ------------------------------------------------------------ step 2: confirm
  return (
    <div className="space-y-4">
      <PageTitle title="Check & Save" hi="जांचें और सेव करें"
        action={<Button variant="ghost" size="sm" onClick={() => setStep("type")}>← Edit text</Button>} />

      {shownWarnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
          <div className="mb-1 flex items-center gap-2 font-semibold"><AlertTriangle className="h-5 w-5" /> Please check</div>
          <ul className="list-disc pl-6 text-[15px]">{shownWarnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      )}

      <Card className="space-y-3">
        <Field label="Customer / ग्राहक">
          <CustomerPicker value={customer} onChange={applyCustomer} suggestions={suggestions} initialQuery={customerText} />
        </Field>
        <Field label="Date / तारीख"><Input type="date" value={date} onChange={(e) => setDate(e.target.value)} max={todayISO()} /></Field>
      </Card>

      <div className="space-y-3">
        {lines.map((l, i) => {
          const amt = lineAmountPaise(l.quantity, l.rate);
          return (
            <Card key={l.key} className={cn("space-y-3", l.warnings.length > 0 && "border-amber-300")}>
              <div className="flex items-center gap-2">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-100 text-sm font-bold text-brand-800">{i + 1}</span>
                <Select aria-label="Product" value={l.product_id ?? ""} onChange={(e) => pickProduct(l.key, e.target.value)} className="flex-1 font-semibold">
                  {l.product_id == null && <option value="">{l.name_en || "Select product"}</option>}
                  {products?.map((p) => <option key={p.id} value={p.id}>{p.name_en}{p.name_hi ? ` / ${p.name_hi}` : ""}</option>)}
                </Select>
                <Button variant="ghost" size="icon" aria-label="Remove line" onClick={() => setLines((ls) => ls.filter((x) => x.key !== l.key))}>
                  <Trash2 className="h-5 w-5 text-red-600" />
                </Button>
              </div>
              <div className="grid grid-cols-[1fr_auto_1fr] items-end gap-2">
                <Field label="Qty / मात्रा">
                  <div className="flex">
                    <Input inputMode="decimal" value={l.quantity} onChange={(e) => update(l.key, { quantity: clean(e.target.value) })} className="rounded-r-none text-right font-semibold" />
                    <Select aria-label="Unit" value={l.unit} onChange={(e) => update(l.key, { unit: e.target.value })} className="w-20 rounded-l-none border-l-0 px-1">
                      {UNITS.map((u) => <option key={u} value={u}>{unitLabel(u)}</option>)}
                    </Select>
                  </div>
                </Field>
                <span className="pb-3 text-stone-400">×</span>
                <Field label="Rate / भाव ₹">
                  <Input inputMode="decimal" value={l.rate} onChange={(e) => update(l.key, { rate: clean(e.target.value), rate_source: "edited" })} className="text-right font-semibold" />
                </Field>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-sm text-stone-500">
                  {l.rate_source === "customer" && <Badge tone="green">Customer rate</Badge>}
                  {l.rate_source === "default" && <Badge>Default rate</Badge>}
                  {l.rate_source === "missing" && <Badge tone="red">Rate missing</Badge>}
                </span>
                <span className="tabular text-xl font-bold">{inr(amt)}</span>
              </div>
              {l.warnings.map((w) => <p key={w} className="text-sm text-amber-800">⚠ {w}</p>)}
            </Card>
          );
        })}
        <Button variant="outline" className="w-full border-dashed" onClick={addLine}><Plus className="h-5 w-5" /> Add item / सामान जोड़ें</Button>
      </div>

      <Card className="space-y-3">
        <div className="grid grid-cols-[1fr_8rem] gap-2">
          <Field label="Jama received / जमा ₹">
            <Input inputMode="decimal" value={payment} onChange={(e) => setPayment(clean(e.target.value))} placeholder="0" className="text-right text-lg font-semibold" />
          </Field>
          <Field label="Mode">
            <Select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="cash">Cash</option><option value="upi">UPI</option><option value="bank">Bank</option><option value="cheque">Cheque</option>
            </Select>
          </Field>
        </div>
        <Field label="Note (optional)"><Input value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
        <label className="flex items-center gap-3 py-1 text-[15px]">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} className="h-5 w-5 accent-brand-700" />
          Remember these rates for this customer
        </label>
      </Card>

      <Card className="tabular space-y-1.5 bg-brand-50 text-[17px]">
        <Row label="Bill total / कुल बिल" value={inr(subtotal)} />
        <Row label="Previous baaki / पिछला बाकी" value={inr(prev)} />
        <Row label="Total / कुल देय" value={inr(prev + subtotal)} bold />
        <Row label="Jama / जमा" value={`- ${inr(pay)}`} />
        <div className="mt-2 flex items-center justify-between border-t border-brand-200 pt-2 text-xl font-bold">
          <span>{finalBal < 0n ? "Advance / अग्रिम" : "Baaki / बाकी"}</span>
          <span className={finalBal > 0n ? "text-red-700" : "text-brand-700"}>{inr(finalBal < 0n ? -finalBal : finalBal)}</span>
        </div>
      </Card>

      <ErrorBox message={error} />
      {problems.length > 0 && <p className="text-center text-[15px] text-red-700">{problems[0]}</p>}
      <div>
        <Button size="lg" className="w-full text-lg" disabled={problems.length > 0} loading={saving} onClick={() => save(false)}>
          <CheckCircle2 className="h-6 w-6" /> {lines.length ? "Save Bill / बिल सेव करें" : "Save Jama / जमा सेव करें"}
        </Button>
      </div>

      <Sheet open={!!dupWarn} onClose={() => setDupWarn(null)} title="Same bill already made?">
        <p className="mb-4 text-stone-700">A bill for <b>{customer?.name}</b> with the same total {inr(subtotal)} was saved a few minutes ago ({dupWarn}). Save another one?</p>
        <div className="flex gap-2">
          <Button variant="outline" className="flex-1" onClick={() => setDupWarn(null)}>No, go back</Button>
          <Button className="flex-1" onClick={() => { setDupWarn(null); save(true); }}>Yes, save again</Button>
        </div>
      </Sheet>
    </div>
  );
}

function Row({ label, value, bold }: { label: string; value: string; bold?: boolean }) {
  return <div className={cn("flex justify-between", bold && "font-semibold")}><span className="text-stone-600">{label}</span><span>{value}</span></div>;
}
