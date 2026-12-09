import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..database import get_db
from ..deps import get_current_user
from ..models import Customer, CustomerProductRate, Product, User
from ..money import money, today
from ..schemas import CustomerCreate, CustomerIn, CustomerOut, CustomerRateIn, CustomerRateOut, LedgerOut
from ..services import ledger

router = APIRouter(prefix="/api/customers", tags=["customers"])


def to_out(c: Customer, totals: dict | None) -> CustomerOut:
    o = CustomerOut.model_validate(c)
    if totals:
        o.total_purchases, o.total_payments = totals["total_purchases"], totals["total_payments"]
        o.balance, o.last_activity = totals["balance"], totals["last_activity"]
    return o


@router.get("", response_model=list[CustomerOut])
def list_customers(q: str | None = None, include_inactive: bool = False, pending_only: bool = False,
                   db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    query = select(Customer).order_by(Customer.name)
    if not include_inactive:
        query = query.where(Customer.is_active.is_(True))
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.where(or_(func.lower(Customer.name).like(like), Customer.phone.like(like)))
    customers = db.execute(query).scalars().all()
    totals = ledger.customer_totals(db, [c.id for c in customers]) if customers else {}
    out = [to_out(c, totals.get(c.id)) for c in customers]
    if pending_only:
        out = sorted((o for o in out if o.balance > 0), key=lambda o: o.balance, reverse=True)
    return out


@router.post("", response_model=CustomerOut, status_code=201)
def create_customer(body: CustomerCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dup = db.execute(select(Customer).where(func.lower(Customer.name) == body.name.lower(),
                                            Customer.is_active.is_(True))).scalar_one_or_none()
    if dup:
        raise HTTPException(409, f"Customer '{dup.name}' already exists")
    c = Customer(**body.model_dump(exclude={"opening_balance"}))
    db.add(c)
    db.flush()
    ob = money(body.opening_balance)
    if ob != 0:
        ledger.post_entry(db, customer_id=c.id, entry_date=today(), entry_type="opening_balance",
                          debit=ob if ob > 0 else 0, credit=-ob if ob < 0 else 0,
                          description="Opening balance (purana baaki)" if ob > 0 else "Opening advance", user_id=user.id)
    audit(db, user.id, "create", "customer", c.id, name=c.name, opening_balance=ob)
    db.commit()
    return to_out(c, ledger.customer_totals(db, [c.id]).get(c.id))


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    c = db.get(Customer, customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    return to_out(c, ledger.customer_totals(db, [c.id]).get(c.id))


@router.put("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(Customer, customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    before = {k: getattr(c, k) for k in body.model_dump()}
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    audit(db, user.id, "update", "customer", c.id, before=before, after=body.model_dump())
    db.commit()
    return to_out(c, ledger.customer_totals(db, [c.id]).get(c.id))


@router.get("/{customer_id}/ledger", response_model=LedgerOut)
def customer_ledger(customer_id: int, date_from: dt.date | None = None, date_to: dt.date | None = None,
                    db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    c = db.get(Customer, customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    return {"customer": to_out(c, ledger.customer_totals(db, [c.id]).get(c.id)),
            "entries": ledger.ledger_rows(db, c.id, date_from, date_to)}


@router.get("/{customer_id}/rates", response_model=list[CustomerRateOut])
def get_rates(customer_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not db.get(Customer, customer_id):
        raise HTTPException(404, "Customer not found")
    rates = dict(db.execute(select(CustomerProductRate.product_id, CustomerProductRate.rate)
                            .where(CustomerProductRate.customer_id == customer_id)).all())
    prods = db.execute(select(Product).where(Product.is_active.is_(True)).order_by(Product.sort_order)).scalars()
    return [CustomerRateOut(product_id=p.id, product_name=p.name_en, product_name_hi=p.name_hi, unit=p.unit,
                            default_rate=p.default_rate, customer_rate=rates.get(p.id)) for p in prods]


@router.put("/{customer_id}/rates", response_model=list[CustomerRateOut])
def set_rates(customer_id: int, body: list[CustomerRateIn], db: Session = Depends(get_db),
              user: User = Depends(get_current_user)):
    """Replace customer-specific rates. Products not in the list fall back to the default rate."""
    if not db.get(Customer, customer_id):
        raise HTTPException(404, "Customer not found")
    existing = {r.product_id: r for r in db.execute(select(CustomerProductRate)
                                                    .where(CustomerProductRate.customer_id == customer_id)).scalars()}
    wanted = {r.product_id: money(r.rate) for r in body}
    for pid, row in existing.items():
        if pid not in wanted:
            db.delete(row)
    for pid, rate in wanted.items():
        if not db.get(Product, pid):
            raise HTTPException(400, f"Unknown product {pid}")
        if pid in existing:
            existing[pid].rate = rate
        else:
            db.add(CustomerProductRate(customer_id=customer_id, product_id=pid, rate=rate))
    audit(db, user.id, "set_rates", "customer", customer_id, rates={str(k): v for k, v in wanted.items()})
    db.commit()
    return get_rates(customer_id, db, user)
