"""Database models.

Money is always NUMERIC(14, 2) and quantities NUMERIC(12, 3) — never floats.

Accounting model (customer khata):
  * every finalized invoice  -> one DEBIT ledger entry
  * every payment (Jama)     -> one CREDIT ledger entry
  * cancelling an invoice    -> a CREDIT reversal entry (invoice row kept, status=cancelled)
  * voiding a payment        -> a DEBIT reversal entry (payment row kept, status=void)
  * outstanding = SUM(debit) - SUM(credit)   (negative => customer has advance/credit)
Ledger rows are append-only; nothing financial is ever updated in place or deleted.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

Money = Numeric(14, 2)
Qty = Numeric(12, 3)


class TimestampMixin:
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="owner")  # owner | staff
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class BusinessSettings(TimestampMixin, Base):
    """Single-row table holding business profile and invoice numbering state."""

    __tablename__ = "business_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    business_name: Mapped[str] = mapped_column(String(200), nullable=False, default="My Dairy")
    business_name_hi: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(120))
    invoice_prefix: Mapped[str] = mapped_column(String(20), nullable=False, default="INV")
    invoice_footer: Mapped[str | None] = mapped_column(Text, default="Dhanyavaad! / धन्यवाद!")
    # Invoice numbering: sequence resets every Indian financial year (April-March)
    invoice_seq_fy: Mapped[str | None] = mapped_column(String(10))
    invoice_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    logo_data: Mapped[bytes | None] = mapped_column(LargeBinary)
    logo_mime: Mapped[str | None] = mapped_column(String(50))


class Customer(TimestampMixin, Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    rates: Mapped[list[CustomerProductRate]] = relationship(back_populates="customer", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_customers_name_lower", func.lower(name)),)


class Product(TimestampMixin, Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name_en: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    name_hi: Mapped[str | None] = mapped_column(String(100))
    aliases: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    unit: Mapped[str] = mapped_column(String(10), nullable=False, default="kg")  # kg | g | litre | ml | piece
    default_rate: Mapped[Decimal] = mapped_column(Money, nullable=False, default=Decimal("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)

    __table_args__ = (CheckConstraint("default_rate >= 0", name="ck_products_rate_nonneg"),)


class CustomerProductRate(TimestampMixin, Base):
    __tablename__ = "customer_product_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    rate: Mapped[Decimal] = mapped_column(Money, nullable=False)

    customer: Mapped[Customer] = relationship(back_populates="rates")
    product: Mapped[Product] = relationship()

    __table_args__ = (
        UniqueConstraint("customer_id", "product_id", name="uq_customer_product_rate"),
        CheckConstraint("rate >= 0", name="ck_cpr_rate_nonneg"),
    )


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    invoice_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="final")  # final | cancelled
    subtotal: Mapped[Decimal] = mapped_column(Money, nullable=False)
    # Snapshots for the printed bill (ledger remains the source of truth)
    previous_balance: Mapped[Decimal] = mapped_column(Money, nullable=False, default=Decimal("0"))
    payment_received: Mapped[Decimal] = mapped_column(Money, nullable=False, default=Decimal("0"))
    balance_after: Mapped[Decimal] = mapped_column(Money, nullable=False, default=Decimal("0"))
    notes: Mapped[str | None] = mapped_column(Text)
    raw_input: Mapped[str | None] = mapped_column(Text)  # original Hinglish text, for audit
    idempotency_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    cancelled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    customer: Mapped[Customer] = relationship()
    items: Mapped[list[InvoiceItem]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="InvoiceItem.line_no"
    )

    __table_args__ = (
        Index("ix_invoices_customer_date", "customer_id", "invoice_date"),
        Index("ix_invoices_date", "invoice_date"),
        CheckConstraint("subtotal >= 0", name="ck_invoices_subtotal_nonneg"),
    )


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), index=True)
    name_en: Mapped[str] = mapped_column(String(100), nullable=False)
    name_hi: Mapped[str | None] = mapped_column(String(100))
    quantity: Mapped[Decimal] = mapped_column(Qty, nullable=False)
    unit: Mapped[str] = mapped_column(String(10), nullable=False)
    rate: Mapped[Decimal] = mapped_column(Money, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)

    invoice: Mapped[Invoice] = relationship(back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_items_qty_pos"),
        CheckConstraint("rate >= 0", name="ck_items_rate_nonneg"),
    )


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"))  # if taken with a bill
    payment_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="cash")  # cash | upi | bank | cheque | other
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")  # active | void
    idempotency_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    voided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    customer: Mapped[Customer] = relationship()

    __table_args__ = (
        Index("ix_payments_customer_date", "customer_id", "payment_date"),
        Index("ix_payments_date", "payment_date"),
        CheckConstraint("amount > 0", name="ck_payments_amount_pos"),
    )


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    entry_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    # invoice | payment | invoice_reversal | payment_reversal | opening_balance
    entry_type: Mapped[str] = mapped_column(String(30), nullable=False)
    debit: Mapped[Decimal] = mapped_column(Money, nullable=False, default=Decimal("0"))
    credit: Mapped[Decimal] = mapped_column(Money, nullable=False, default=Decimal("0"))
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"))
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id", ondelete="RESTRICT"))
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        Index("ix_ledger_customer_date", "customer_id", "entry_date", "id"),
        CheckConstraint("debit >= 0 AND credit >= 0", name="ck_ledger_nonneg"),
        CheckConstraint("(debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)", name="ck_ledger_one_side"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    entity: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (Index("ix_audit_entity", "entity", "entity_id"),)
