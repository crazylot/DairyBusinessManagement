"""Reports + CSV/Excel export. Aggregation is kept DB-agnostic (works on Postgres and SQLite)."""
from __future__ import annotations

import csv
import datetime as dt
import io
from collections import defaultdict
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Customer, Invoice, InvoiceItem, Payment
from ..money import ZERO, format_qty, money, qty, today
from .ledger import customer_totals

REPORTS = {
    "sales": "Sales (daily / weekly / monthly)",
    "customer-sales": "Customer-wise sales",
    "customer-outstanding": "Pending from customers (baaki)",
    "customer-advance": "Advance held for customers (credit)",
    "product-sales": "Product-wise sales",
    "payments": "Payment collection (Jama)",
}


def _period_key(d: dt.date, group: str) -> str:
    if group == "week":
        start = d - dt.timedelta(days=d.weekday())
        return f"{start.isoformat()} to {(start + dt.timedelta(days=6)).isoformat()}"
    if group == "month":
        return d.strftime("%Y-%m")
    return d.isoformat()


def sales_report(db: Session, date_from: dt.date, date_to: dt.date, group: str = "day") -> dict:
    invoices = db.execute(select(Invoice.invoice_date, Invoice.subtotal).where(
        Invoice.status == "final", Invoice.invoice_date.between(date_from, date_to))).all()
    pays = db.execute(select(Payment.payment_date, Payment.amount).where(
        Payment.status == "active", Payment.payment_date.between(date_from, date_to))).all()
    agg: dict[str, dict] = defaultdict(lambda: {"bills": 0, "sales": ZERO, "collected": ZERO})
    for d, sub in invoices:
        r = agg[_period_key(d, group)]
        r["bills"] += 1
        r["sales"] += money(sub)
    for d, amt in pays:
        agg[_period_key(d, group)]["collected"] += money(amt)
    rows = [{"period": k, **v} for k, v in sorted(agg.items())]
    return {"columns": [("period", "Period"), ("bills", "Bills"), ("sales", "Sales ₹"), ("collected", "Jama ₹")],
            "rows": rows, "totals": {"period": "Total", "bills": sum(r["bills"] for r in rows),
                                     "sales": sum((r["sales"] for r in rows), ZERO),
                                     "collected": sum((r["collected"] for r in rows), ZERO)}}


def customer_sales_report(db: Session, date_from: dt.date, date_to: dt.date) -> dict:
    q = (select(Customer.id, Customer.name, func.count(Invoice.id), func.sum(Invoice.subtotal))
         .join(Invoice, Invoice.customer_id == Customer.id)
         .where(Invoice.status == "final", Invoice.invoice_date.between(date_from, date_to))
         .group_by(Customer.id, Customer.name))
    pay = dict(db.execute(select(Payment.customer_id, func.sum(Payment.amount)).where(
        Payment.status == "active", Payment.payment_date.between(date_from, date_to)).group_by(Payment.customer_id)).all())
    rows = [{"customer": n, "bills": c, "sales": money(s), "collected": money(pay.get(cid))}
            for cid, n, c, s in db.execute(q)]
    rows.sort(key=lambda r: r["sales"], reverse=True)
    return {"columns": [("customer", "Customer"), ("bills", "Bills"), ("sales", "Sales ₹"), ("collected", "Jama ₹")],
            "rows": rows, "totals": {"customer": "Total", "bills": sum(r["bills"] for r in rows),
                                     "sales": sum((r["sales"] for r in rows), ZERO),
                                     "collected": sum((r["collected"] for r in rows), ZERO)}}


def _balance_rows(db: Session, positive: bool) -> list[dict]:
    totals = customer_totals(db)
    rows = []
    for c in db.execute(select(Customer).order_by(Customer.name)).scalars():
        t = totals.get(c.id)
        if not t or (t["balance"] <= 0 if positive else t["balance"] >= 0):
            continue
        rows.append({"customer_id": c.id, "customer": c.name, "phone": c.phone or "",
                     "purchases": t["total_purchases"], "payments": t["total_payments"],
                     "balance": abs(t["balance"]),
                     "last_activity": t["last_activity"].isoformat() if t["last_activity"] else ""})
    rows.sort(key=lambda r: r["balance"], reverse=True)
    return rows


def outstanding_report(db: Session) -> dict:
    """Money customers still have to pay us (positive balances only)."""
    rows = _balance_rows(db, positive=True)
    return {"columns": [("customer", "Customer"), ("phone", "Phone"), ("purchases", "Total Bills ₹"),
                        ("payments", "Total Jama ₹"), ("balance", "Baaki ₹"), ("last_activity", "Last entry")],
            "rows": rows, "totals": {"customer": f"Total ({len(rows)} customers)",
                                     "balance": sum((r["balance"] for r in rows), ZERO)}}


def advance_report(db: Session) -> dict:
    """Customers who paid more than their bills: this is money we hold for them (customer credit)."""
    rows = _balance_rows(db, positive=False)
    return {"columns": [("customer", "Customer"), ("phone", "Phone"), ("purchases", "Total Bills ₹"),
                        ("payments", "Total Jama ₹"), ("balance", "Advance ₹"), ("last_activity", "Last entry")],
            "rows": rows, "totals": {"customer": f"Total ({len(rows)} customers)",
                                     "balance": sum((r["balance"] for r in rows), ZERO)}}


def product_sales_report(db: Session, date_from: dt.date, date_to: dt.date) -> dict:
    q = (select(InvoiceItem.name_en, InvoiceItem.unit, func.sum(InvoiceItem.quantity), func.sum(InvoiceItem.amount))
         .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
         .where(Invoice.status == "final", Invoice.invoice_date.between(date_from, date_to))
         .group_by(InvoiceItem.name_en, InvoiceItem.unit))
    rows = []
    for name, unit, qsum, amt in db.execute(q):
        qs, a = qty(qsum), money(amt)
        rows.append({"product": name, "quantity": qs, "unit": unit, "amount": a,
                     "avg_rate": money(a / qs) if qs else ZERO})
    rows.sort(key=lambda r: r["amount"], reverse=True)
    return {"columns": [("product", "Product"), ("quantity", "Qty"), ("unit", "Unit"),
                        ("amount", "Amount ₹"), ("avg_rate", "Avg rate ₹")],
            "rows": rows, "totals": {"product": "Total", "amount": sum((r["amount"] for r in rows), ZERO)}}


def payments_report(db: Session, date_from: dt.date, date_to: dt.date) -> dict:
    q = (select(Payment, Customer.name).join(Customer, Customer.id == Payment.customer_id)
         .where(Payment.payment_date.between(date_from, date_to)).order_by(Payment.payment_date, Payment.id))
    rows = [{"date": p.payment_date.isoformat(), "customer": n, "mode": p.mode.upper(), "amount": money(p.amount),
             "status": "Cancelled" if p.status == "void" else "OK", "note": p.note or ""} for p, n in db.execute(q)]
    active = [r for r in rows if r["status"] == "OK"]
    return {"columns": [("date", "Date"), ("customer", "Customer"), ("mode", "Mode"), ("amount", "Amount ₹"),
                        ("status", "Status"), ("note", "Note")],
            "rows": rows, "totals": {"date": "Total", "amount": sum((r["amount"] for r in active), ZERO)}}


def build_report(db: Session, kind: str, date_from: dt.date | None, date_to: dt.date | None, group: str = "day") -> dict:
    date_to = date_to or today()
    date_from = date_from or date_to.replace(day=1)
    if kind == "sales":
        data = sales_report(db, date_from, date_to, group)
    elif kind == "customer-sales":
        data = customer_sales_report(db, date_from, date_to)
    elif kind == "customer-outstanding":
        data = outstanding_report(db)
    elif kind == "customer-advance":
        data = advance_report(db)
    elif kind == "product-sales":
        data = product_sales_report(db, date_from, date_to)
    elif kind == "payments":
        data = payments_report(db, date_from, date_to)
    else:
        raise ValueError("Unknown report")
    data.update(title=REPORTS[kind], kind=kind, date_from=date_from, date_to=date_to)
    return data


def to_csv(data: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    keys = [k for k, _ in data["columns"]]
    w.writerow([label for _, label in data["columns"]])
    for r in data["rows"]:
        w.writerow([r.get(k, "") for k in keys])
    if data.get("totals"):
        w.writerow([data["totals"].get(k, "") for k in keys])
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM so Excel shows ₹ / Hindi correctly


def to_xlsx(data: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = data["kind"][:30]
    ws.append([data["title"]])
    ws["A1"].font = Font(bold=True, size=13)
    if data["kind"] not in ("customer-outstanding", "customer-advance"):
        ws.append([f"From {data['date_from']} to {data['date_to']}"])
    ws.append([])
    keys = [k for k, _ in data["columns"]]
    ws.append([label for _, label in data["columns"]])
    hdr = ws.max_row
    for c in ws[hdr]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="166534")
    for r in data["rows"]:
        ws.append([float(v) if isinstance(v, Decimal) else v for v in (r.get(k, "") for k in keys)])
    if data.get("totals"):
        ws.append([float(v) if isinstance(v, Decimal) else v for v in (data["totals"].get(k, "") for k in keys)])
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
    for i, k in enumerate(keys, start=1):
        ws.column_dimensions[ws.cell(row=hdr, column=i).column_letter].width = 26 if k in ("customer", "period", "product", "note") else 15
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ overview + timeline
MAX_DAYS = 400


def summary_report(db: Session, date_from: dt.date, date_to: dt.date) -> dict:
    """Overview for the Reports tab, kept in three separate buckets:
    sales in the period, money pending from customers, and advance we hold for customers."""
    days = (date_to - date_from).days + 1
    if days > MAX_DAYS:
        raise ValueError(f"Please choose at most {MAX_DAYS} days")
    daily = {date_from + dt.timedelta(days=i): {"bills": 0, "sales": ZERO, "jama": ZERO} for i in range(days)}
    for d, sub in db.execute(select(Invoice.invoice_date, Invoice.subtotal).where(
            Invoice.status == "final", Invoice.invoice_date.between(date_from, date_to))):
        daily[d]["bills"] += 1
        daily[d]["sales"] += money(sub)
    for d, amt in db.execute(select(Payment.payment_date, Payment.amount).where(
            Payment.status == "active", Payment.payment_date.between(date_from, date_to))):
        daily[d]["jama"] += money(amt)

    sales = sum((v["sales"] for v in daily.values()), ZERO)
    jama = sum((v["jama"] for v in daily.values()), ZERO)
    bills = sum(v["bills"] for v in daily.values())
    selling_days = sum(1 for v in daily.values() if v["bills"])
    pending = _balance_rows(db, positive=True)
    advance = _balance_rows(db, positive=False)
    receivable = sum((r["balance"] for r in pending), ZERO)
    held = sum((r["balance"] for r in advance), ZERO)
    best = max(daily.items(), key=lambda kv: kv[1]["sales"]) if daily else None
    return {
        "date_from": date_from, "date_to": date_to,
        "period": {
            "sales": sales, "jama": jama, "bills": bills, "days": days, "selling_days": selling_days,
            "avg_daily_sales": money(sales / selling_days) if selling_days else ZERO,
            "best_day": {"date": best[0], "sales": best[1]["sales"]} if best and best[1]["sales"] > 0 else None,
        },
        "balances": {  # always "as of now", independent of the period
            "receivable": receivable, "receivable_customers": len(pending),
            "advance": held, "advance_customers": len(advance),
            "net": receivable - held,
        },
        "daily": [{"date": d, **v} for d, v in sorted(daily.items(), reverse=True)],
        "top_pending": pending[:5],
        "advances": advance[:5],
    }


def activity(db: Session, date_from: dt.date, date_to: dt.date) -> dict:
    """Every bill and Jama in the period, grouped by day (newest first), for the Home tab."""
    if (date_to - date_from).days + 1 > MAX_DAYS:
        raise ValueError(f"Please choose at most {MAX_DAYS} days")
    from sqlalchemy.orm import selectinload  # local: only needed here

    events: dict[dt.date, list[dict]] = defaultdict(list)
    invs = db.execute(select(Invoice).options(selectinload(Invoice.items), selectinload(Invoice.customer))
                      .where(Invoice.invoice_date.between(date_from, date_to))).scalars()
    for inv in invs:
        events[inv.invoice_date].append({
            "type": "bill", "id": inv.id, "created_at": inv.created_at, "customer_id": inv.customer_id,
            "customer_name": inv.customer.name, "amount": money(inv.subtotal), "status": inv.status,
            "reference": inv.invoice_number,
            "detail": ", ".join(f"{i.name_en} {format_qty(i.quantity)}{i.unit}" for i in inv.items),
        })
    pays = db.execute(select(Payment, Customer.name).join(Customer, Customer.id == Payment.customer_id)
                      .where(Payment.payment_date.between(date_from, date_to)))
    for p, name in pays:
        events[p.payment_date].append({
            "type": "jama", "id": p.id, "created_at": p.created_at, "customer_id": p.customer_id,
            "customer_name": name, "amount": money(p.amount), "status": p.status, "reference": p.mode.upper(),
            "detail": p.note or "", "invoice_id": p.invoice_id,
        })

    days, tot = [], {"sales": ZERO, "bills": 0, "jama": ZERO, "jama_count": 0, "cancelled": 0}
    for d in sorted(events, reverse=True):
        items = sorted(events[d], key=lambda e: (e["created_at"], e["type"]), reverse=True)
        s = sum((e["amount"] for e in items if e["type"] == "bill" and e["status"] == "final"), ZERO)
        j = sum((e["amount"] for e in items if e["type"] == "jama" and e["status"] == "active"), ZERO)
        tot["sales"] += s
        tot["jama"] += j
        tot["bills"] += sum(1 for e in items if e["type"] == "bill" and e["status"] == "final")
        tot["jama_count"] += sum(1 for e in items if e["type"] == "jama" and e["status"] == "active")
        tot["cancelled"] += sum(1 for e in items if e["status"] in ("cancelled", "void"))
        days.append({"date": d, "sales": s, "jama": j, "items": items})
    return {"date_from": date_from, "date_to": date_to, "totals": tot, "days": days}
