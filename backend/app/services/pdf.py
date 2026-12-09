"""Bilingual (English + Hindi) PDF invoice using fpdf2 + HarfBuzz text shaping.

Why fpdf2 rather than ReportLab: Devanagari needs complex text shaping (conjuncts like क्ख,
pre-base matras like ि). fpdf2's HarfBuzz integration renders these correctly; ReportLab does not
out of the box. Page size is A5 so the bill is readable on a phone when shared on WhatsApp.
"""
from __future__ import annotations

import io
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from ..models import BusinessSettings, Invoice
from ..money import format_inr, format_qty, money

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
GREEN = (22, 101, 52)
LIGHT = (240, 247, 242)
GREY = (90, 90, 90)


class InvoicePDF(FPDF):
    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="A5")
        self.add_font("Noto", "", str(FONT_DIR / "NotoSans-Regular.ttf"))
        self.add_font("Noto", "B", str(FONT_DIR / "NotoSans-Bold.ttf"))
        self.add_font("NotoDeva", "", str(FONT_DIR / "NotoSansDevanagari-Regular.ttf"))
        self.add_font("NotoDeva", "B", str(FONT_DIR / "NotoSansDevanagari-Bold.ttf"))
        self.set_fallback_fonts(["NotoDeva"], exact_match=False)
        self.set_text_shaping(True)
        self.set_margins(10, 10, 10)
        self.set_auto_page_break(True, margin=14)
        self.footer_text = ""

    def footer(self):
        self.set_y(-11)
        self.set_font("Noto", "", 7)
        self.set_text_color(*GREY)
        self.cell(0, 4, f"{self.footer_text}   ·   Page {self.page_no()}/{{nb}}", align="C")


def _unit_label(unit: str) -> str:
    return {"litre": "L", "piece": "pc", "packet": "pkt"}.get(unit, unit)


def render_invoice_pdf(inv: Invoice, bs: BusinessSettings) -> bytes:
    pdf = InvoicePDF()
    pdf.footer_text = "Computer generated bill"
    pdf.alias_nb_pages()
    pdf.add_page()
    w = pdf.epw

    # ---------------- header
    top = pdf.get_y()
    text_x = pdf.l_margin
    if bs.logo_data:
        try:
            pdf.image(io.BytesIO(bs.logo_data), x=pdf.l_margin, y=top, h=18)
            text_x = pdf.l_margin + 22
        except Exception:  # bad image should never block billing
            pass
    pdf.set_xy(text_x, top)
    pdf.set_text_color(*GREEN)
    pdf.set_font("Noto", "B", 15)
    title = bs.business_name + (f" / {bs.business_name_hi}" if bs.business_name_hi else "")
    pdf.multi_cell(w - (text_x - pdf.l_margin), 7, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(*GREY)
    pdf.set_font("Noto", "", 8.5)
    contact = " | ".join(x for x in [bs.address, f"Ph: {bs.phone}" if bs.phone else None, bs.email] if x)
    if contact:
        pdf.set_x(text_x)
        pdf.multi_cell(w - (text_x - pdf.l_margin), 4.2, contact, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_y(max(pdf.get_y(), top + 19) + 1)
    pdf.set_draw_color(*GREEN)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + w, pdf.get_y())
    pdf.ln(2)

    # ---------------- bill meta
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Noto", "B", 12)
    pdf.cell(w / 2, 7, "BILL / बिल")
    pdf.set_font("Noto", "", 9)
    pdf.cell(w / 2, 7, f"No: {inv.invoice_number}", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(w / 2, 5, "")
    pdf.cell(w / 2, 5, f"Date / दिनांक: {inv.invoice_date.strftime('%d-%m-%Y')}", align="R",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    c = inv.customer
    pdf.ln(1)
    pdf.set_fill_color(*LIGHT)
    pdf.set_font("Noto", "", 8)
    pdf.set_text_color(*GREY)
    pdf.cell(w, 5, "  Customer / ग्राहक", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Noto", "B", 11)
    pdf.cell(w, 6, f"  {c.name}", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    details = " | ".join(x for x in [c.phone, c.address] if x)
    if details:
        pdf.set_font("Noto", "", 8.5)
        pdf.multi_cell(w, 4.5, f"  {details}", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(3)

    # ---------------- items table
    cols = (7, 51, 22, 20, 28)  # sums to 128 = A5 epw
    pdf.set_font("Noto", "B", 8.5)
    pdf.set_fill_color(*GREEN)
    pdf.set_text_color(255, 255, 255)
    for label, cw, al in zip(("#", "Product / सामान", "Qty / मात्रा", "Rate / भाव", "Amount / रकम"), cols,
                             ("C", "L", "R", "R", "R")):
        pdf.cell(cw, 7, label, border=0, align=al, fill=True)
    pdf.ln(7)
    pdf.set_text_color(0, 0, 0)
    for i, it in enumerate(inv.items):
        name = it.name_en + (f" / {it.name_hi}" if it.name_hi else "")
        fill = i % 2 == 1
        pdf.set_fill_color(*LIGHT)
        pdf.set_font("Noto", "", 9)
        # name may wrap: measure its height first
        lines = pdf.multi_cell(cols[1], 6, name, dry_run=True, output="LINES")
        h = 6 * max(1, len(lines))
        if pdf.will_page_break(h):
            pdf.add_page()
        x, y = pdf.get_x(), pdf.get_y()
        pdf.cell(cols[0], h, str(i + 1), align="C", fill=fill)
        pdf.multi_cell(cols[1], 6, name, fill=fill, new_x=XPos.RIGHT, new_y=YPos.TOP, max_line_height=6)
        pdf.set_xy(x + cols[0] + cols[1], y)
        pdf.cell(cols[2], h, f"{format_qty(it.quantity)} {_unit_label(it.unit)}", align="R", fill=fill)
        pdf.cell(cols[3], h, format_inr(it.rate), align="R", fill=fill)
        pdf.set_font("Noto", "B", 9)
        pdf.cell(cols[4], h, format_inr(it.amount), align="R", fill=fill, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_draw_color(*GREEN)
    pdf.set_line_width(0.3)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + w, pdf.get_y())
    pdf.ln(2)

    # ---------------- totals
    bal = money(inv.balance_after)
    rows = [
        ("Subtotal / कुल बिल", format_inr(inv.subtotal), False),
        ("Previous Balance / पिछला बाकी", format_inr(inv.previous_balance), False),
        ("Total / कुल देय", format_inr(money(inv.previous_balance) + money(inv.subtotal)), True),
        ("Jama / जमा", format_inr(inv.payment_received), False),
    ]
    label_w, val_w = 62, 34
    x0 = pdf.l_margin + w - label_w - val_w
    if pdf.will_page_break(40):
        pdf.add_page()
    for label, val, bold in rows:
        pdf.set_x(x0)
        pdf.set_font("Noto", "B" if bold else "", 9.5)
        pdf.cell(label_w, 6, label, align="R")
        pdf.cell(val_w, 6, val, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1)
    pdf.set_x(x0)
    pdf.set_fill_color(*GREEN)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Noto", "B", 11)
    if bal >= 0:
        pdf.cell(label_w, 9, "Balance Due / बाकी  ", align="R", fill=True)
        pdf.cell(val_w, 9, format_inr(bal) + " ", align="R", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        pdf.cell(label_w, 9, "Advance / अग्रिम  ", align="R", fill=True)
        pdf.cell(val_w, 9, format_inr(-bal) + " ", align="R", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0, 0, 0)

    if inv.notes:
        pdf.ln(3)
        pdf.set_font("Noto", "", 8.5)
        pdf.multi_cell(w, 4.5, f"Note: {inv.notes}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    if bs.invoice_footer:
        pdf.ln(4)
        pdf.set_font("Noto", "B", 10)
        pdf.set_text_color(*GREEN)
        pdf.multi_cell(w, 5, bs.invoice_footer, align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    if inv.status == "cancelled":
        _cancel_stamp(pdf, inv.cancel_reason)

    return bytes(pdf.output())


def _cancel_stamp(pdf: FPDF, reason: str | None) -> None:
    for page in range(1, pdf.pages_count + 1):
        pdf.page = page
        with pdf.rotation(30, x=pdf.w / 2, y=pdf.h / 2):
            pdf.set_font("Noto", "B", 44)
            pdf.set_text_color(200, 30, 30)
            pdf.set_xy(0, pdf.h / 2 - 12)
            pdf.cell(pdf.w, 14, "CANCELLED", align="C")
            pdf.set_font("Noto", "B", 20)
            pdf.set_xy(0, pdf.h / 2 + 3)
            pdf.cell(pdf.w, 10, "रद्द", align="C")
    pdf.page = pdf.pages_count
