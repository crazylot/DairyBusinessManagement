"""Invoice creation, cancellation and the parse -> preview step."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..audit import audit
from ..models import BusinessSettings, Customer, CustomerProductRate, Invoice, InvoiceItem, Product
from ..money import ZERO, financial_year, format_inr, format_qty, line_amount, money, qty, today
from . import ledger
from .parser import ProductRef, parse_bill, rank_customers


class BillingError(ValueError):
    pass


# ------------------------------------------------------------------ settings / numbering
def get_business(db: Session, lock: bool = False) -> BusinessSettings:
    q = select(BusinessSettings).order_by(BusinessSettings.id).limit(1)
    if lock:
        q = q.with_for_update()
    bs = db.execute(q).scalar_one_or_none()
    if bs is None:
        bs = BusinessSettings(business_name="My Dairy")
        db.add(bs)
        db.flush()
    return bs


def next_invoice_number(db: Session, on: dt.date) -> str:
    """Gapless per-financial-year number, e.g. INV/26-27/0001. Locks the settings row."""
    bs = get_business(db, lock=True)
    fy = financial_year(on)
    if bs.invoice_seq_fy != fy:
        bs.invoice_seq_fy, bs.invoice_seq = fy, 0
    bs.invoice_seq += 1
    return f"{bs.invoice_prefix}/{fy}/{bs.invoice_seq:04d}"


# ------------------------------------------------------------------ rates
def product_refs(db: Session) -> list[ProductRef]:
    prods = db.execute(select(Product).where(Product.is_active.is_(True)).order_by(Product.sort_order)).scalars()
    return [ProductRef(p.id, p.name_en, p.name_hi, list(p.aliases or []), p.unit, money(p.default_rate)) for p in prods]


def customer_rates(db: Session, customer_id: int | None) -> dict[int, Decimal]:
    if not customer_id:
        return {}
    rows = db.execute(select(CustomerProductRate.product_id, CustomerProductRate.rate)
                      .where(CustomerProductRate.customer_id == customer_id))
    return {pid: money(r) for pid, r in rows}


def resolve_rate(typed: Decimal | None, product: ProductRef | None, cust_rates: dict[int, Decimal]) -> tuple[Decimal | None, str]:
    """Typed rate > customer-specific rate > product default rate."""
    if typed is not None:
        return money(typed), "typed"
    if product and product.id in cust_rates:
        return cust_rates[product.id], "customer"
    if product and product.default_rate > 0:
        return product.default_rate, "default"
    return None, "missing"


# ------------------------------------------------------------------ preview
def preview(db: Session, text: str, customer_id: int | None = None) -> dict:
    products = product_refs(db)
    parsed = parse_bill(text, products)
    warnings = list(parsed.warnings)

    customers = [(c.id, c.name) for c in db.execute(
        select(Customer).where(Customer.is_active.is_(True))).scalars()]
    by_id = {c.id: c for c in db.execute(select(Customer)).scalars()} if customers else {}
    suggestions = []
    chosen = None
    if customer_id:
        c = db.get(Customer, customer_id)
        if c:
            chosen = {"id": c.id, "name": c.name, "phone": c.phone, "score": 1.0}
    if parsed.customer_text:
        ranked = rank_customers(parsed.customer_text, customers)
        suggestions = [{"id": cid, "name": n, "phone": by_id[cid].phone, "score": s} for cid, n, s in ranked]
        if chosen is None and ranked:
            top = ranked[0]
            second = ranked[1][2] if len(ranked) > 1 else 0
            if top[2] >= 0.85 and top[2] - second >= 0.05:
                chosen = suggestions[0]
        if chosen is None:
            warnings.append(f"Customer '{parsed.customer_text}' not found — select or add the customer")
    elif chosen is None:
        warnings.append("Customer name not found — please select the customer")

    cust_rates = customer_rates(db, chosen["id"] if chosen else None)
    items, subtotal = [], ZERO
    for it in parsed.items:
        rate, source = resolve_rate(it.rate, it.product, cust_rates)
        amount = line_amount(it.quantity, rate) if (it.quantity and rate is not None) else None
        w = list(it.warnings)
        if rate is None:
            w.append("Rate not found")
        items.append({
            "product_id": it.product.id if it.product else None,
            "name_en": it.product.name_en if it.product else it.raw,
            "name_hi": it.product.name_hi if it.product else None,
            "quantity": it.quantity, "unit": it.unit or (it.product.unit if it.product else "kg"),
            "rate": rate, "rate_source": source, "amount": amount, "raw": it.raw, "warnings": w,
        })
        subtotal += amount or ZERO

    prev = ledger.customer_balance(db, chosen["id"]) if chosen else ZERO
    payment = money(parsed.payment_amount)
    return {
        "customer_text": parsed.customer_text, "customer": chosen, "customer_suggestions": suggestions,
        "items": items, "payment_amount": payment, "payment_mode": parsed.payment_mode,
        "subtotal": money(subtotal), "previous_balance": prev, "total_payable": money(prev + subtotal),
        "balance_after": money(prev + subtotal - payment), "unparsed": parsed.unparsed, "warnings": warnings,
    }


# ------------------------------------------------------------------ create / cancel
def find_recent_duplicate(db: Session, customer_id: int, subtotal: Decimal, minutes: int = 10) -> Invoice | None:
    """A bill for the same customer with the same total in the last few minutes is probably a double entry."""
    now = dt.datetime.now(dt.timezone.utc)
    recent = db.execute(select(Invoice).where(Invoice.customer_id == customer_id, Invoice.status == "final")
                        .order_by(Invoice.id.desc()).limit(5)).scalars()
    for inv in recent:
        created = inv.created_at if inv.created_at.tzinfo else inv.created_at.replace(tzinfo=dt.timezone.utc)
        if now - created <= dt.timedelta(minutes=minutes) and money(inv.subtotal) == money(subtotal):
            return inv
    return None


def create_invoice(db: Session, data, user_id: int | None = None) -> tuple[Invoice, bool]:
    """Create a finalized invoice + debit ledger entry (+ optional Jama) atomically.

    Amounts are always recomputed on the server; client totals are never trusted.
    Returns (invoice, created) — created=False when the idempotency key was already used.
    """
    existing = db.execute(select(Invoice).where(Invoice.idempotency_key == data.idempotency_key)).scalar_one_or_none()
    if existing:
        return existing, False

    try:
        customer = ledger.lock_customer(db, data.customer_id)
        if not customer.is_active:
            raise BillingError("This customer is deactivated")
        inv_date = data.invoice_date or today()
        products = {p.id: p for p in db.execute(select(Product)).scalars()}

        items, subtotal = [], ZERO
        for n, it in enumerate(data.items, start=1):
            if it.product_id is not None and it.product_id not in products:
                raise BillingError(f"Unknown product in line {n}")
            q, r = qty(it.quantity), money(it.rate)
            if q <= 0:
                raise BillingError(f"Quantity must be more than zero (line {n})")
            amt = line_amount(q, r)
            prod = products.get(it.product_id) if it.product_id else None
            items.append(InvoiceItem(line_no=n, product_id=it.product_id,
                                     name_en=it.name_en.strip() or (prod.name_en if prod else "Item"),
                                     name_hi=it.name_hi or (prod.name_hi if prod else None),
                                     quantity=q, unit=it.unit, rate=r, amount=amt))
            subtotal += amt
        subtotal = money(subtotal)
        payment = money(data.payment_amount)
        prev = ledger.customer_balance(db, customer.id)

        inv = Invoice(invoice_number=next_invoice_number(db, inv_date), customer_id=customer.id,
                      invoice_date=inv_date, status="final", subtotal=subtotal, previous_balance=prev,
                      payment_received=payment, balance_after=money(prev + subtotal - payment), notes=data.notes,
                      raw_input=data.raw_input, idempotency_key=data.idempotency_key, created_by_id=user_id,
                      items=items)
        db.add(inv)
        db.flush()

        if subtotal > 0:
            summary = ", ".join(f"{i.name_en} {format_qty(i.quantity)}{i.unit}" for i in items)
            ledger.post_entry(db, customer_id=customer.id, entry_date=inv_date, entry_type="invoice", debit=subtotal,
                              invoice_id=inv.id, description=f"Bill {inv.invoice_number}: {summary}"[:500],
                              user_id=user_id)
        if payment > 0:
            ledger.record_payment(db, customer_id=customer.id, amount=payment, payment_date=inv_date,
                                  mode=data.payment_mode, note=f"with bill {inv.invoice_number}", invoice_id=inv.id,
                                  idempotency_key=f"inv-{data.idempotency_key}"[:64], user_id=user_id, commit=False)

        if getattr(data, "remember_rates", False):
            latest = {it.product_id: money(it.rate) for it in data.items if it.product_id}  # last line wins
            for pid, rate in latest.items():
                _upsert_customer_rate(db, customer.id, pid, rate)

        audit(db, user_id, "create", "invoice", inv.id, number=inv.invoice_number, customer_id=customer.id,
              subtotal=subtotal, payment=payment)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(inv)
    return inv, True


def _upsert_customer_rate(db: Session, customer_id: int, product_id: int, rate: Decimal) -> None:
    row = db.execute(select(CustomerProductRate).where(CustomerProductRate.customer_id == customer_id,
                                                       CustomerProductRate.product_id == product_id)).scalar_one_or_none()
    if row is None:
        db.add(CustomerProductRate(customer_id=customer_id, product_id=product_id, rate=rate))
    elif money(row.rate) != rate:
        row.rate = rate


def cancel_invoice(db: Session, invoice_id: int, reason: str, user_id: int | None = None) -> Invoice:
    """Void an invoice: keep the record, mark cancelled, post a credit reversal for the bill amount.

    Jama taken along with the bill is NOT reversed automatically (the cash was really received);
    it stays as customer credit unless the user cancels that payment separately.
    """
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise BillingError("Invoice not found")
    if inv.status == "cancelled":
        raise BillingError("Invoice is already cancelled")
    try:
        ledger.lock_customer(db, inv.customer_id)
        inv.status = "cancelled"
        inv.cancelled_at = dt.datetime.now(dt.timezone.utc)
        inv.cancel_reason = reason
        if money(inv.subtotal) > 0:
            ledger.post_entry(db, customer_id=inv.customer_id, entry_date=today(), entry_type="invoice_reversal",
                              credit=inv.subtotal, invoice_id=inv.id,
                              description=f"Bill {inv.invoice_number} cancelled: {reason}", user_id=user_id)
        audit(db, user_id, "cancel", "invoice", inv.id, number=inv.invoice_number, reason=reason)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return inv


def load_invoice(db: Session, invoice_id: int) -> Invoice | None:
    return db.execute(select(Invoice).options(selectinload(Invoice.items), selectinload(Invoice.customer))
                      .where(Invoice.id == invoice_id)).scalar_one_or_none()


# ------------------------------------------------------------------ sharing
def whatsapp_message(inv: Invoice, business_name: str) -> str:
    name = inv.customer.name
    lines = [f"Namaste {name} ji,", "", f"Aapka {inv.invoice_date.strftime('%d-%m-%Y')} ka dairy bill "
             f"({inv.invoice_number}) attached hai.", ""]
    for it in inv.items:
        lines.append(f"• {it.name_en} {format_qty(it.quantity)} {it.unit} × {format_inr(it.rate)} = {format_inr(it.amount)}")
    lines += ["", f"Total Bill: {format_inr(inv.subtotal)}"]
    if money(inv.previous_balance) != 0:
        lines.append(f"Pichhla Baaki: {format_inr(inv.previous_balance)}")
    lines.append(f"Jama: {format_inr(inv.payment_received)}")
    bal = money(inv.balance_after)
    lines.append(f"Baaki: {format_inr(bal)}" if bal >= 0 else f"Advance: {format_inr(-bal)}")
    if inv.status == "cancelled":
        lines.insert(0, "*BILL CANCELLED*")
    lines += ["", "Dhanyavaad!", business_name]
    return "\n".join(lines)
