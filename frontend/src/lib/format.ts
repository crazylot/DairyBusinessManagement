// Money display + exact preview math in integer paise (no floating point).
// The server always recomputes the final amounts; this is only for the live preview.

export function toPaise(v: string | number | null | undefined): bigint {
  if (v === null || v === undefined || v === "") return 0n;
  const s = String(v).replace(/,/g, "").trim();
  if (!/^-?\d*(\.\d*)?$/.test(s)) return 0n;
  const neg = s.startsWith("-");
  const [w, f = ""] = s.replace("-", "").split(".");
  const frac = (f + "000").slice(0, 3); // 3 digits to round half-up to 2
  let p = BigInt(w || "0") * 100n + BigInt(frac.slice(0, 2));
  if (Number(frac[2]) >= 5) p += 1n;
  return neg ? -p : p;
}

function toMilli(v: string | number | null | undefined): bigint {
  if (v === null || v === undefined || v === "") return 0n;
  const s = String(v).replace(/,/g, "").trim();
  if (!/^\d*(\.\d*)?$/.test(s)) return 0n;
  const [w, f = ""] = s.split(".");
  return BigInt(w || "0") * 1000n + BigInt((f + "000").slice(0, 3));
}

/** quantity × rate, rounded half-up to paise. */
export function lineAmountPaise(qty: string | number | null, rate: string | number | null): bigint {
  const prod = toMilli(qty) * toPaise(rate); // paise * 1000
  return (prod + 500n) / 1000n;
}

export function paiseToString(p: bigint): string {
  const neg = p < 0n;
  const a = neg ? -p : p;
  const s = `${a / 100n}.${(a % 100n).toString().padStart(2, "0")}`;
  return neg ? `-${s}` : s;
}

/** ₹12,34,567 (Indian grouping, hides .00) */
export function inr(v: string | number | bigint | null | undefined, opts: { sign?: boolean } = {}): string {
  const p = typeof v === "bigint" ? v : toPaise(v ?? 0);
  const neg = p < 0n;
  const a = neg ? -p : p;
  const whole = (a / 100n).toString();
  const frac = (a % 100n).toString().padStart(2, "0");
  let grouped = whole;
  if (whole.length > 3) {
    const head = whole.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
    grouped = `${head},${whole.slice(-3)}`;
  }
  const body = `₹${grouped}${frac === "00" ? "" : "." + frac}`;
  return neg ? `-${body}` : opts.sign && p > 0n ? `+${body}` : body;
}

export function num(v: string | null | undefined): number {
  return v ? Number(v) : 0;
}

export function qtyStr(v: string | number): string {
  const n = Number(v);
  return Number.isInteger(n) ? String(n) : String(parseFloat(n.toFixed(3)));
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function todayISO(): string {
  const d = new Date();
  const off = d.getTimezoneOffset();
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 10);
}

export const unitLabel = (u: string) => ({ litre: "L", piece: "pc", packet: "pkt" } as Record<string, string>)[u] ?? u;

export function waLink(phone: string | null | undefined, text: string): string {
  let digits = (phone || "").replace(/\D/g, "");
  if (digits.length === 10) digits = "91" + digits;
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
}

/** Server timestamps may arrive without a zone (SQLite stores UTC): treat those as UTC. */
export function fmtTime(ts: string | null | undefined): string {
  if (!ts) return "";
  const s = /[zZ]|[+-]\d\d:?\d\d$/.test(ts) ? ts : ts + "Z";
  return new Date(s).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
}

export function dayLabel(iso: string): string {
  const t = todayISO();
  const y = new Date(); y.setDate(y.getDate() - 1);
  const yISO = new Date(y.getTime() - y.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const d = new Date(iso + "T00:00:00");
  const base = d.toLocaleDateString("en-IN", { weekday: "short", day: "2-digit", month: "short" });
  return iso === t ? `Today · ${base}` : iso === yISO ? `Yesterday · ${base}` : base;
}
