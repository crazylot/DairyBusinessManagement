"use client";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
const TOKEN_KEY = "dairy_token";
const USER_KEY = "dairy_user";

export type User = { id: number; username: string; full_name: string; role: "owner" | "staff" };

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function safeGet(key: string): string | null {
  try { return localStorage.getItem(key); } catch { return null; }
}

export function getToken() { return safeGet(TOKEN_KEY); }
export function getUser(): User | null {
  const raw = safeGet(USER_KEY);
  try { return raw ? (JSON.parse(raw) as User) : null; } catch { return null; }
}
export function saveSession(token: string, user: User) {
  try { localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(USER_KEY, JSON.stringify(user)); } catch { /* private mode */ }
}
export function clearSession() {
  try { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(USER_KEY); } catch { /* ignore */ }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "No internet / server not reachable. Please try again.");
  }
  if (res.status === 401 && !path.startsWith("/api/auth/login")) {
    clearSession();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) window.location.href = "/login";
  }
  if (!res.ok) {
    let msg = `Error ${res.status}`;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : msg; } catch { /* not json */ }
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") || "";
  if (res.status === 204) return undefined as T;
  if (ct.includes("application/json")) return (await res.json()) as T;
  return (await res.blob()) as unknown as T;
}

export const api = {
  get: <T,>(p: string) => request<T>(p),
  post: <T,>(p: string, body?: unknown) => request<T>(p, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body ?? {}) }),
  put: <T,>(p: string, body?: unknown) => request<T>(p, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  del: <T,>(p: string) => request<T>(p, { method: "DELETE" }),
  blob: (p: string) => request<Blob>(p),
};

export function newKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID().replace(/-/g, "");
  return Math.random().toString(36).slice(2) + Date.now().toString(36) + Math.random().toString(36).slice(2);
}

// ---------- shared types ----------
export type Customer = {
  id: number; name: string; phone: string | null; address: string | null; notes: string | null; is_active: boolean;
  total_purchases: string; total_payments: string; balance: string; last_activity: string | null;
};
export type Product = {
  id: number; name_en: string; name_hi: string | null; aliases: string[]; unit: string; default_rate: string;
  is_active: boolean; sort_order: number;
};
export type InvoiceItem = { line_no: number; product_id: number | null; name_en: string; name_hi: string | null; quantity: string; unit: string; rate: string; amount: string };
export type Invoice = {
  id: number; invoice_number: string; customer_id: number; customer_name: string; customer_phone: string | null;
  invoice_date: string; status: "final" | "cancelled"; subtotal: string; previous_balance: string; payment_received: string;
  balance_after: string; notes: string | null; cancel_reason: string | null; created_at: string; items: InvoiceItem[];
  current_balance: string | null; whatsapp_message: string | null;
};
export type InvoiceSummary = {
  id: number; invoice_number: string; customer_id: number; customer_name: string; invoice_date: string;
  status: string; subtotal: string; payment_received: string; items_summary: string;
};
export type Payment = {
  id: number; customer_id: number; customer_name: string; invoice_id: number | null; payment_date: string; amount: string;
  mode: string; note: string | null; status: "active" | "void"; void_reason: string | null; created_at: string; balance_after: string | null;
};
export type LedgerRow = {
  id: number; entry_date: string; entry_type: string; description: string | null; debit: string; credit: string;
  running_balance: string; invoice_id: number | null; invoice_number: string | null; payment_id: number | null;
};
export const UNITS = ["kg", "g", "litre", "ml", "piece", "packet", "dozen"] as const;
