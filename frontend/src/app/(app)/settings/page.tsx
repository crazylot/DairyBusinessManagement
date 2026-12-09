"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LogOut, Pencil, Plus } from "lucide-react";
import { api, clearSession, getUser, type Product, UNITS, type User } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { inr, unitLabel } from "@/lib/format";
import { PageTitle } from "@/components/AppShell";
import { Badge, Button, Card, ErrorBox, Field, Input, Select, Sheet, Spinner, Textarea } from "@/components/ui";

type Biz = { business_name: string; business_name_hi: string | null; address: string | null; phone: string | null; email: string | null; invoice_prefix: string; invoice_footer: string | null; has_logo: boolean };

export default function SettingsPage() {
  const router = useRouter();
  const [me, setMe] = useState<User | null>(null);
  useEffect(() => setMe(getUser()), []);
  const owner = me?.role === "owner";
  return (
    <div className="space-y-6">
      <PageTitle title="Settings" hi="सेटिंग" />
      <ProductsSection />
      {owner && <BusinessSection />}
      <PasswordSection />
      {owner && <UsersSection />}
      <Button variant="outline" className="w-full" onClick={() => { clearSession(); router.replace("/login"); }}>
        <LogOut className="h-5 w-5" /> Logout
      </Button>
    </div>
  );
}

function ProductsSection() {
  const { data, loading, reload } = useApi<Product[]>("/api/products?include_inactive=true");
  const [editing, setEditing] = useState<Product | "new" | null>(null);
  return (
    <section>
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-lg font-bold">Products & rates / सामान और भाव</h2>
        <Button size="sm" onClick={() => setEditing("new")}><Plus className="h-4 w-4" /> Add</Button>
      </div>
      {loading && !data ? <Spinner /> : (
        <Card className="divide-y divide-stone-100 p-0">
          {data?.map((p) => (
            <button key={p.id} onClick={() => setEditing(p)} className="flex w-full items-center justify-between px-4 py-3 text-left active:bg-stone-50">
              <div>
                <div className="font-semibold">{p.name_en} {p.name_hi && <span className="font-normal text-stone-500">/ {p.name_hi}</span>} {!p.is_active && <Badge tone="red">Off</Badge>}</div>
                <div className="truncate text-sm text-stone-500">{p.aliases.join(", ")}</div>
              </div>
              <div className="flex items-center gap-2"><span className="tabular font-bold">{inr(p.default_rate)}/{unitLabel(p.unit)}</span><Pencil className="h-4 w-4 text-stone-400" /></div>
            </button>
          ))}
        </Card>
      )}
      <ProductSheet product={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload(); }} />
    </section>
  );
}

function ProductSheet({ product, onClose, onSaved }: { product: Product | "new" | null; onClose: () => void; onSaved: () => void }) {
  const p = product === "new" ? null : product;
  const [f, setF] = useState({ name_en: "", name_hi: "", aliases: "", unit: "kg", default_rate: "", is_active: true, sort_order: 100 });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (!product) return;
    setError(null);
    setF(p ? { name_en: p.name_en, name_hi: p.name_hi ?? "", aliases: p.aliases.join(", "), unit: p.unit, default_rate: p.default_rate, is_active: p.is_active, sort_order: p.sort_order }
      : { name_en: "", name_hi: "", aliases: "", unit: "kg", default_rate: "", is_active: true, sort_order: 100 });
  }, [product, p]);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    const body = { ...f, name_hi: f.name_hi || null, aliases: f.aliases.split(/[,\n]/).map((s) => s.trim()).filter(Boolean) };
    try {
      if (p) await api.put(`/api/products/${p.id}`, body); else await api.post("/api/products", body);
      onSaved();
    } catch (err) { setError((err as Error).message); } finally { setSaving(false); }
  }
  return (
    <Sheet open={!!product} onClose={onClose} title={p ? `Edit ${p.name_en}` : "New product / नया सामान"}>
      <form onSubmit={save} className="space-y-3">
        <div className="grid grid-cols-2 gap-2">
          <Field label="Name (English) *"><Input value={f.name_en} onChange={(e) => setF({ ...f, name_en: e.target.value })} required /></Field>
          <Field label="नाम (हिंदी)"><Input value={f.name_hi} onChange={(e) => setF({ ...f, name_hi: e.target.value })} /></Field>
        </div>
        <Field label="Other names (comma separated)" hint="Words you may type for this item, e.g. mawa, khoya, खोया">
          <Textarea rows={2} value={f.aliases} onChange={(e) => setF({ ...f, aliases: e.target.value })} />
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Rate ₹ *"><Input inputMode="decimal" value={f.default_rate} onChange={(e) => setF({ ...f, default_rate: e.target.value.replace(/[^\d.]/g, "") })} required /></Field>
          <Field label="Per unit">
            <Select value={f.unit} onChange={(e) => setF({ ...f, unit: e.target.value })}>{UNITS.map((u) => <option key={u} value={u}>{u}</option>)}</Select>
          </Field>
        </div>
        <label className="flex items-center gap-3"><input type="checkbox" className="h-5 w-5 accent-brand-700" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} /> Active (show in billing)</label>
        <ErrorBox message={error} />
        <div className="flex gap-2"><Button type="button" variant="outline" className="flex-1" onClick={onClose}>Cancel</Button><Button type="submit" className="flex-1" loading={saving}>Save</Button></div>
      </form>
    </Sheet>
  );
}

function BusinessSection() {
  const { data, setData } = useApi<Biz>("/api/settings");
  const [f, setF] = useState<Biz | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => { if (data) setF(data); }, [data]);
  if (!f) return <Spinner />;
  const set = (k: keyof Biz, v: string) => setF({ ...f, [k]: v });
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true); setError(null); setMsg(null);
    try { setData(await api.put<Biz>("/api/settings", f)); setMsg("Saved ✓"); } catch (err) { setError((err as Error).message); } finally { setSaving(false); }
  }
  async function upload(file: File) {
    const fd = new FormData(); fd.append("file", file);
    try { setData(await api.post<Biz>("/api/settings/logo", fd)); setMsg("Logo uploaded ✓"); } catch (err) { setError((err as Error).message); }
  }
  return (
    <section>
      <h2 className="mb-2 text-lg font-bold">Business details (on bill) / दुकान की जानकारी</h2>
      <Card>
        <form onSubmit={save} className="space-y-3">
          <Field label="Business name *"><Input value={f.business_name} onChange={(e) => set("business_name", e.target.value)} required /></Field>
          <Field label="नाम (हिंदी)"><Input value={f.business_name_hi ?? ""} onChange={(e) => set("business_name_hi", e.target.value)} /></Field>
          <Field label="Address / पता"><Input value={f.address ?? ""} onChange={(e) => set("address", e.target.value)} /></Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Phone"><Input type="tel" value={f.phone ?? ""} onChange={(e) => set("phone", e.target.value)} /></Field>
            <Field label="Bill no. prefix"><Input value={f.invoice_prefix} onChange={(e) => set("invoice_prefix", e.target.value.replace(/[^A-Za-z0-9-]/g, ""))} /></Field>
          </div>
          <Field label="Bill footer"><Input value={f.invoice_footer ?? ""} onChange={(e) => set("invoice_footer", e.target.value)} /></Field>
          <Field label="Logo (PNG/JPG, under 1 MB)" hint={f.has_logo ? "Logo is set. Upload again to replace." : "Optional"}>
            <input type="file" accept="image/png,image/jpeg" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} className="block w-full text-[15px]" />
          </Field>
          <ErrorBox message={error} />
          {msg && <p className="font-semibold text-brand-700">{msg}</p>}
          <Button type="submit" className="w-full" loading={saving}>Save details</Button>
        </form>
      </Card>
    </section>
  );
}

function PasswordSection() {
  const [cur, setCur] = useState(""); const [nw, setNw] = useState("");
  const [msg, setMsg] = useState<string | null>(null); const [error, setError] = useState<string | null>(null);
  async function save(e: React.FormEvent) {
    e.preventDefault(); setMsg(null); setError(null);
    try { await api.post("/api/auth/change-password", { current_password: cur, new_password: nw }); setCur(""); setNw(""); setMsg("Password changed ✓"); }
    catch (err) { setError((err as Error).message); }
  }
  return (
    <section>
      <h2 className="mb-2 text-lg font-bold">Change password</h2>
      <Card>
        <form onSubmit={save} className="space-y-3">
          <Field label="Current password"><Input type="password" value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" required /></Field>
          <Field label="New password (min 6)"><Input type="password" value={nw} onChange={(e) => setNw(e.target.value)} autoComplete="new-password" minLength={6} required /></Field>
          <ErrorBox message={error} />{msg && <p className="font-semibold text-brand-700">{msg}</p>}
          <Button type="submit" variant="outline" className="w-full">Update password</Button>
        </form>
      </Card>
    </section>
  );
}

function UsersSection() {
  const { data, reload } = useApi<User[]>("/api/auth/users");
  const [f, setF] = useState({ username: "", full_name: "", password: "", role: "staff" });
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault(); setError(null);
    try { await api.post("/api/auth/users", f); setOpen(false); setF({ username: "", full_name: "", password: "", role: "staff" }); reload(); }
    catch (err) { setError((err as Error).message); }
  }
  return (
    <section>
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-lg font-bold">Staff logins</h2>
        <Button size="sm" variant="outline" onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> Add</Button>
      </div>
      <Card className="divide-y divide-stone-100 p-0">
        {data?.map((u) => <div key={u.id} className="flex justify-between px-4 py-3"><span>{u.full_name || u.username} <span className="text-stone-500">({u.username})</span></span><Badge tone={u.role === "owner" ? "green" : "neutral"}>{u.role}</Badge></div>)}
      </Card>
      <Sheet open={open} onClose={() => setOpen(false)} title="New login">
        <form onSubmit={save} className="space-y-3">
          <Field label="Username"><Input value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} autoCapitalize="none" required /></Field>
          <Field label="Full name"><Input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Password (min 6)"><Input type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} minLength={6} required /></Field>
          <Field label="Role"><Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="staff">Staff (billing only)</option><option value="owner">Owner (full access)</option></Select></Field>
          <ErrorBox message={error} />
          <Button type="submit" className="w-full">Create login</Button>
        </form>
      </Sheet>
    </section>
  );
}
