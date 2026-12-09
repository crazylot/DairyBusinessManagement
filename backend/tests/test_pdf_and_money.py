"""12. Hindi + English PDF generation, and money helpers."""
import io
from decimal import Decimal

from pypdf import PdfReader

from app.money import financial_year, format_inr, line_amount


def test_pdf_has_english_and_hindi(client, products, xyz, key):
    items = [
        {"product_id": products["Mava"]["id"], "name_en": "Mava", "name_hi": "मावा", "quantity": "20", "unit": "kg", "rate": "250"},
        {"product_id": products["Butter"]["id"], "name_en": "Butter", "name_hi": "मक्खन", "quantity": "1", "unit": "kg", "rate": "500"},
    ]
    client.put("/api/settings", json={"business_name": "Shree Dairy", "business_name_hi": "श्री डेयरी",
                                      "address": "Main Bazar", "phone": "9999999999", "invoice_prefix": "SD"})
    inv = client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"], "items": items,
                                             "payment_amount": "1000"}).json()
    r = client.get(f"/api/invoices/{inv['id']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content[:5] == b"%PDF-"
    reader = PdfReader(io.BytesIO(r.content))
    text = "".join(p.extract_text() for p in reader.pages)
    for needle in ("Shree Dairy", "SD/", "XYZ", "Mava", "Butter", "5,000", "5,500", "4,500", "Balance Due"):
        assert needle in text, needle
    fonts = {str(f) for p in reader.pages for f in p["/Resources"]["/Font"].values()}
    font_names = " ".join(str(p["/Resources"]["/Font"][k].get_object()["/BaseFont"]) for p in reader.pages
                          for k in p["/Resources"]["/Font"])
    assert "NotoSansDevanagari" in font_names and "NotoSans" in font_names, (fonts, font_names)


def test_cancelled_pdf_and_long_bill(client, products, xyz, key):
    many = [{"product_id": products["Dahi"]["id"], "name_en": "Dahi", "quantity": str(i + 1), "unit": "kg", "rate": "70"}
            for i in range(40)]
    inv = client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"], "items": many}).json()
    client.post(f"/api/invoices/{inv['id']}/cancel", json={"reason": "test"})
    r = client.get(f"/api/invoices/{inv['id']}/pdf")
    reader = PdfReader(io.BytesIO(r.content))
    assert len(reader.pages) >= 2
    assert "CANCELLED" in reader.pages[0].extract_text()


def test_format_inr_indian_grouping():
    assert format_inr(Decimal("13000")) == "₹13,000"
    assert format_inr(Decimal("1234567.5")) == "₹12,34,567.50"
    assert format_inr(Decimal("-4000")) == "-₹4,000"
    assert format_inr(Decimal("999")) == "₹999"


def test_line_amount_no_float_errors():
    assert line_amount("0.1", "3") == Decimal("0.30")
    assert line_amount("1.005", "1") == Decimal("1.01")  # half-up, not banker's rounding
    assert financial_year(__import__("datetime").date(2027, 3, 31)) == "26-27"
