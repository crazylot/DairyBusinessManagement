import Link from "next/link";
import type { InvoiceSummary } from "@/lib/api";
import { fmtDate, inr } from "@/lib/format";
import { Badge, cn } from "@/components/ui";

export function InvoiceRow({ inv }: { inv: InvoiceSummary }) {
  return (
    <Link href={`/invoices/${inv.id}`} className="flex items-center justify-between gap-3 px-4 py-3 active:bg-stone-50">
      <div className="min-w-0">
        <div className="flex items-center gap-2 font-semibold">
          <span className="truncate">{inv.customer_name}</span>
          {inv.status === "cancelled" && <Badge tone="red">Cancelled</Badge>}
        </div>
        <div className="truncate text-[13px] text-stone-500">{fmtDate(inv.invoice_date)} · {inv.items_summary}</div>
      </div>
      <div className={cn("tabular shrink-0 font-bold", inv.status === "cancelled" && "text-stone-400 line-through")}>{inr(inv.subtotal)}</div>
    </Link>
  );
}
