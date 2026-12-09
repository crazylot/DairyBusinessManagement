"use client";
import { useState } from "react";
import { FileText, Send } from "lucide-react";
import type { Invoice } from "@/lib/api";
import { openPdf, shareInvoice } from "@/lib/hooks";
import { Button } from "@/components/ui";

export function ShareButtons({ inv }: { inv: Invoice }) {
  const [busy, setBusy] = useState<"share" | "pdf" | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  return (
    <div className="space-y-2">
      <Button variant="whatsapp" size="lg" className="w-full text-lg" loading={busy === "share"}
        onClick={async () => {
          setBusy("share"); setMsg(null);
          try {
            const r = await shareInvoice(inv);
            if (r === "fallback") setMsg("PDF downloaded. Attach it in the WhatsApp chat that just opened.");
          } catch (e) { setMsg((e as Error).message); } finally { setBusy(null); }
        }}>
        <Send className="h-5 w-5" /> Share on WhatsApp
      </Button>
      <Button variant="outline" className="w-full" loading={busy === "pdf"}
        onClick={async () => { setBusy("pdf"); try { await openPdf(inv); } finally { setBusy(null); } }}>
        <FileText className="h-5 w-5" /> View / Download PDF
      </Button>
      {msg && <p className="text-center text-sm text-stone-600">{msg}</p>}
    </div>
  );
}
