import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import get_current_user
from ..models import Customer, Invoice, User
from ..money import format_qty
from ..schemas import (CancelIn, DuplicateCheckIn, InvoiceCreate, InvoiceOut, InvoiceSummary, ParseIn, ParseOut)
from ..services import billing, ledger
from ..services.pdf import render_invoice_pdf

router = APIRouter(prefix="/api", tags=["billing"])


def invoice_out(db: Session, inv: Invoice) -> InvoiceOut:
    bs = billing.get_business(db)
    return InvoiceOut(
        id=inv.id, invoice_number=inv.invoice_number, customer_id=inv.customer_id, customer_name=inv.customer.name,
        customer_phone=inv.customer.phone, invoice_date=inv.invoice_date, status=inv.status, subtotal=inv.subtotal,
        previous_balance=inv.previous_balance, payment_received=inv.payment_received,
        balance_after=inv.balance_after, notes=inv.notes, cancel_reason=inv.cancel_reason, created_at=inv.created_at,
        items=inv.items, current_balance=ledger.customer_balance(db, inv.customer_id),
        whatsapp_message=billing.whatsapp_message(inv, bs.business_name))


def summary(inv: Invoice) -> InvoiceSummary:
    return InvoiceSummary(
        id=inv.id, invoice_number=inv.invoice_number, customer_id=inv.customer_id, customer_name=inv.customer.name,
        invoice_date=inv.invoice_date, status=inv.status, subtotal=inv.subtotal,
        payment_received=inv.payment_received,
        items_summary=", ".join(f"{i.name_en} {format_qty(i.quantity)}{i.unit}" for i in inv.items))


@router.post("/billing/parse", response_model=ParseOut)
def parse(body: ParseIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Read Hinglish text and return a suggested bill. Nothing is saved."""
    return billing.preview(db, body.text, body.customer_id)


@router.post("/billing/duplicate-check")
def duplicate_check(body: DuplicateCheckIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    inv = billing.find_recent_duplicate(db, body.customer_id, body.subtotal)
    return {"duplicate": bool(inv), "invoice_id": inv.id if inv else None,
            "invoice_number": inv.invoice_number if inv else None}


@router.post("/invoices", response_model=InvoiceOut)
def create_invoice(body: InvoiceCreate, response: Response, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    try:
        inv, created = billing.create_invoice(db, body, user.id)
    except (billing.BillingError, ledger.LedgerError) as e:
        raise HTTPException(400, str(e))
    response.status_code = 201 if created else 200
    return invoice_out(db, billing.load_invoice(db, inv.id))


@router.get("/invoices", response_model=list[InvoiceSummary])
def list_invoices(customer_id: int | None = None, date_from: dt.date | None = None, date_to: dt.date | None = None,
                  q: str | None = None, limit: int = 50, offset: int = 0,
                  db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    query = (select(Invoice).options(selectinload(Invoice.items), selectinload(Invoice.customer))
             .order_by(Invoice.invoice_date.desc(), Invoice.id.desc()).limit(min(limit, 200)).offset(offset))
    if customer_id:
        query = query.where(Invoice.customer_id == customer_id)
    if date_from:
        query = query.where(Invoice.invoice_date >= date_from)
    if date_to:
        query = query.where(Invoice.invoice_date <= date_to)
    if q:
        query = query.join(Customer).where(Customer.name.ilike(f"%{q}%") | Invoice.invoice_number.ilike(f"%{q}%"))
    return [summary(i) for i in db.execute(query).scalars()]


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    inv = billing.load_invoice(db, invoice_id)
    if not inv:
        raise HTTPException(404, "Invoice not found")
    return invoice_out(db, inv)


@router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceOut)
def cancel_invoice(invoice_id: int, body: CancelIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        billing.cancel_invoice(db, invoice_id, body.reason, user.id)
    except billing.BillingError as e:
        raise HTTPException(400, str(e))
    return invoice_out(db, billing.load_invoice(db, invoice_id))


@router.get("/invoices/{invoice_id}/pdf")
def invoice_pdf(invoice_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    inv = billing.load_invoice(db, invoice_id)
    if not inv:
        raise HTTPException(404, "Invoice not found")
    pdf = render_invoice_pdf(inv, billing.get_business(db))
    fname = f"{inv.invoice_number.replace('/', '-')}_{inv.customer.name.replace(' ', '_')}.pdf"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{fname.encode("ascii", "ignore").decode()}"'})
