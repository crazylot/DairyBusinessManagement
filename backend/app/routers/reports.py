import datetime as dt
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import get_current_user
from ..models import Invoice, Payment, User
from ..money import ZERO, money, today
from ..services import reports
from ..services.ledger import customer_totals
from .invoices import summary

router = APIRouter(prefix="/api", tags=["reports"])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    t = today()
    month_start = t.replace(day=1)

    def sales_between(a: dt.date, b: dt.date):
        n, s = db.execute(select(func.count(Invoice.id), func.coalesce(func.sum(Invoice.subtotal), 0))
                          .where(Invoice.status == "final", Invoice.invoice_date.between(a, b))).one()
        return n, money(s)

    def paid_between(a: dt.date, b: dt.date):
        return money(db.execute(select(func.coalesce(func.sum(Payment.amount), 0))
                                .where(Payment.status == "active", Payment.payment_date.between(a, b))).scalar())

    today_count, today_sales = sales_between(t, t)
    month_count, month_sales = sales_between(month_start, t)
    totals = customer_totals(db)
    outstanding = sum((v["balance"] for v in totals.values() if v["balance"] > 0), ZERO)
    advance = sum((-v["balance"] for v in totals.values() if v["balance"] < 0), ZERO)

    from ..models import Customer  # local import to keep module light
    names = {c.id: (c.name, c.phone) for c in db.execute(select(Customer)).scalars()}
    pending = sorted(((cid, v) for cid, v in totals.items() if v["balance"] > 0), key=lambda x: x[1]["balance"],
                     reverse=True)[:10]
    recent = db.execute(select(Invoice).options(selectinload(Invoice.items), selectinload(Invoice.customer))
                        .order_by(Invoice.id.desc()).limit(8)).scalars()
    return {
        "date": t, "today_sales": today_sales, "today_invoices": today_count, "today_payments": paid_between(t, t),
        "month_sales": month_sales, "month_invoices": month_count, "month_payments": paid_between(month_start, t),
        "total_outstanding": outstanding, "total_advance": advance,
        "pending_customers": [{"id": cid, "name": names[cid][0], "phone": names[cid][1], "balance": v["balance"],
                               "last_activity": v["last_activity"]} for cid, v in pending],
        "recent_invoices": [summary(i) for i in recent],
    }


def _range(date_from: dt.date | None, date_to: dt.date | None, default_days: int = 0) -> tuple[dt.date, dt.date]:
    date_to = date_to or today()
    date_from = date_from or (date_to - dt.timedelta(days=default_days))
    if date_from > date_to:
        raise HTTPException(400, "'From' date is after 'To' date")
    return date_from, date_to


@router.get("/activity")
def activity(date_from: dt.date | None = None, date_to: dt.date | None = None,
             db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Bills + Jama grouped by day. Defaults to today."""
    a, b = _range(date_from, date_to)
    try:
        return reports.activity(db, a, b)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/reports/summary")
def report_summary(date_from: dt.date | None = None, date_to: dt.date | None = None,
                   db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Sales for the period + pending and advance balances (as of now), kept separate."""
    a, b = _range(date_from, date_to, default_days=29)
    try:
        return reports.summary_report(db, a, b)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/reports/{kind}")
def report(kind: Literal["sales", "customer-sales", "customer-outstanding", "customer-advance", "product-sales",
                         "payments"],
           date_from: dt.date | None = None, date_to: dt.date | None = None,
           group: Literal["day", "week", "month"] = "day", format: Literal["json", "csv", "xlsx"] = "json",
           db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(400, "'From' date is after 'To' date")
    data = reports.build_report(db, kind, date_from, date_to, group)
    if format == "json":
        return {**data, "columns": [{"key": k, "label": label} for k, label in data["columns"]]}
    fname = f"{kind}_{data['date_from']}_{data['date_to']}"
    if format == "csv":
        return Response(reports.to_csv(data), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{fname}.csv"'})
    return Response(reports.to_xlsx(data),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fname}.xlsx"'})
