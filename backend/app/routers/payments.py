import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Customer, Payment, User
from ..schemas import CancelIn, PaymentCreate, PaymentOut
from ..services import ledger

router = APIRouter(prefix="/api/payments", tags=["payments"])


def out(db: Session, p: Payment, with_balance: bool = False) -> PaymentOut:
    o = PaymentOut(id=p.id, customer_id=p.customer_id, customer_name=p.customer.name, invoice_id=p.invoice_id,
                   payment_date=p.payment_date, amount=p.amount, mode=p.mode, note=p.note, status=p.status,
                   void_reason=p.void_reason, created_at=p.created_at)
    if with_balance:
        o.balance_after = ledger.customer_balance(db, p.customer_id)
    return o


@router.post("", response_model=PaymentOut)
def create_payment(body: PaymentCreate, response: Response, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    c = db.get(Customer, body.customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    try:
        p, created = ledger.record_payment(db, customer_id=c.id, amount=body.amount, payment_date=body.payment_date,
                                           mode=body.mode, note=body.note, idempotency_key=body.idempotency_key,
                                           user_id=user.id)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    response.status_code = 201 if created else 200
    db.refresh(p)
    return out(db, p, with_balance=True)


@router.get("", response_model=list[PaymentOut])
def list_payments(customer_id: int | None = None, date_from: dt.date | None = None, date_to: dt.date | None = None,
                  limit: int = 50, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    q = select(Payment).order_by(Payment.payment_date.desc(), Payment.id.desc()).limit(min(limit, 200))
    if customer_id:
        q = q.where(Payment.customer_id == customer_id)
    if date_from:
        q = q.where(Payment.payment_date >= date_from)
    if date_to:
        q = q.where(Payment.payment_date <= date_to)
    return [out(db, p) for p in db.execute(q).scalars()]


@router.post("/{payment_id}/void", response_model=PaymentOut)
def void(payment_id: int, body: CancelIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        p = ledger.void_payment(db, payment_id, body.reason, user.id)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    return out(db, p, with_balance=True)
