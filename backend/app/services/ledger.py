"""Customer ledger: balances and payments.

Outstanding is ALWAYS derived from ledger rows: SUM(debit) - SUM(credit).
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..models import Customer, Invoice, LedgerEntry, Payment
from ..money import ZERO, money, today


class LedgerError(ValueError):
    pass


def lock_customer(db: Session, customer_id: int) -> Customer:
    """Row-lock the customer (Postgres SELECT ... FOR UPDATE) so concurrent bills/payments serialize."""
    c = db.execute(select(Customer).where(Customer.id == customer_id).with_for_update()).scalar_one_or_none()
    if c is None:
        raise LedgerError("Customer not found")
    return c


def customer_balance(db: Session, customer_id: int) -> Decimal:
    debit, credit = db.execute(
        select(func.coalesce(func.sum(LedgerEntry.debit), 0), func.coalesce(func.sum(LedgerEntry.credit), 0)).where(
            LedgerEntry.customer_id == customer_id)
    ).one()
    return money(debit) - money(credit)


def customer_totals(db: Session, customer_ids: list[int] | None = None) -> dict[int, dict]:
    """Per-customer purchases, payments, balance and last activity date in one query."""
    purchases = func.sum(
        func.coalesce(LedgerEntry.debit, 0)).filter(LedgerEntry.entry_type.in_(["invoice", "opening_balance"]))
    reversals = func.sum(func.coalesce(LedgerEntry.credit, 0)).filter(LedgerEntry.entry_type == "invoice_reversal")
    payments = func.sum(func.coalesce(LedgerEntry.credit, 0)).filter(LedgerEntry.entry_type == "payment")
    pay_rev = func.sum(func.coalesce(LedgerEntry.debit, 0)).filter(LedgerEntry.entry_type == "payment_reversal")
    q = select(
        LedgerEntry.customer_id,
        purchases, reversals, payments, pay_rev,
        func.sum(LedgerEntry.debit), func.sum(LedgerEntry.credit), func.max(LedgerEntry.entry_date),
    ).group_by(LedgerEntry.customer_id)
    if customer_ids is not None:
        q = q.where(LedgerEntry.customer_id.in_(customer_ids))
    out = {}
    for cid, pur, rev, pay, prev, deb, cred, last in db.execute(q):
        out[cid] = {
            "total_purchases": money(pur) - money(rev),
            "total_payments": money(pay) - money(prev),
            "balance": money(deb) - money(cred),
            "last_activity": last,
        }
    return out


def post_entry(db: Session, *, customer_id: int, entry_date: dt.date, entry_type: str, debit=ZERO, credit=ZERO,
               invoice_id: int | None = None, payment_id: int | None = None, description: str | None = None,
               user_id: int | None = None) -> LedgerEntry:
    debit, credit = money(debit), money(credit)
    if (debit > 0) == (credit > 0) or debit < 0 or credit < 0:
        raise LedgerError("A ledger entry must be either a debit or a credit")
    e = LedgerEntry(customer_id=customer_id, entry_date=entry_date, entry_type=entry_type, debit=debit,
                    credit=credit, invoice_id=invoice_id, payment_id=payment_id, description=description,
                    created_by_id=user_id)
    db.add(e)
    db.flush()
    return e


def record_payment(db: Session, *, customer_id: int, amount, payment_date: dt.date | None = None, mode: str = "cash",
                   note: str | None = None, idempotency_key: str | None = None, invoice_id: int | None = None,
                   user_id: int | None = None, commit: bool = True) -> tuple[Payment, bool]:
    """Record a Jama. Returns (payment, created). Re-submitting the same idempotency key returns the original."""
    if idempotency_key:
        existing = db.execute(select(Payment).where(Payment.idempotency_key == idempotency_key)).scalar_one_or_none()
        if existing:
            return existing, False
    amount = money(amount)
    if amount <= 0:
        raise LedgerError("Amount must be more than zero")
    customer = lock_customer(db, customer_id)
    pdate = payment_date or today()
    p = Payment(customer_id=customer.id, amount=amount, payment_date=pdate, mode=mode, note=note,
                idempotency_key=idempotency_key, invoice_id=invoice_id, created_by_id=user_id)
    db.add(p)
    db.flush()
    label = {"cash": "Cash", "upi": "UPI", "bank": "Bank", "cheque": "Cheque"}.get(mode, mode.title())
    post_entry(db, customer_id=customer.id, entry_date=pdate, entry_type="payment", credit=amount, payment_id=p.id,
               invoice_id=invoice_id, description=f"Jama ({label})" + (f" - {note}" if note else ""), user_id=user_id)
    audit(db, user_id, "create", "payment", p.id, customer_id=customer.id, amount=amount, mode=mode,
          invoice_id=invoice_id)
    if commit:
        db.commit()
    return p, True


def void_payment(db: Session, payment_id: int, reason: str, user_id: int | None = None) -> Payment:
    p = db.get(Payment, payment_id)
    if p is None:
        raise LedgerError("Payment not found")
    if p.status == "void":
        raise LedgerError("Payment is already cancelled")
    lock_customer(db, p.customer_id)
    p.status = "void"
    p.voided_at = dt.datetime.now(dt.timezone.utc)
    p.void_reason = reason
    post_entry(db, customer_id=p.customer_id, entry_date=today(), entry_type="payment_reversal", debit=p.amount,
               payment_id=p.id, invoice_id=p.invoice_id, description=f"Jama cancelled: {reason}", user_id=user_id)
    audit(db, user_id, "void", "payment", p.id, amount=p.amount, reason=reason)
    db.commit()
    return p


def ledger_rows(db: Session, customer_id: int, date_from: dt.date | None = None, date_to: dt.date | None = None):
    """Ledger entries in date order with running balance. Opening balance before date_from is carried."""
    q = (select(LedgerEntry, Invoice.invoice_number)
         .outerjoin(Invoice, Invoice.id == LedgerEntry.invoice_id)
         .where(LedgerEntry.customer_id == customer_id)
         .order_by(LedgerEntry.entry_date, LedgerEntry.id))
    running = ZERO
    rows = []
    if date_from:
        d, c = db.execute(select(func.coalesce(func.sum(LedgerEntry.debit), 0),
                                 func.coalesce(func.sum(LedgerEntry.credit), 0))
                          .where(LedgerEntry.customer_id == customer_id, LedgerEntry.entry_date < date_from)).one()
        running = money(d) - money(c)
        q = q.where(LedgerEntry.entry_date >= date_from)
    if date_to:
        q = q.where(LedgerEntry.entry_date <= date_to)
    for e, inv_no in db.execute(q):
        running = running + money(e.debit) - money(e.credit)
        rows.append({
            "id": e.id, "entry_date": e.entry_date, "entry_type": e.entry_type, "description": e.description,
            "debit": money(e.debit), "credit": money(e.credit), "running_balance": running,
            "invoice_id": e.invoice_id, "invoice_number": inv_no, "payment_id": e.payment_id,
        })
    return rows
