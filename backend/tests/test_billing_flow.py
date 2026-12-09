"""End-to-end API tests for customers, products, invoices, payments and the ledger."""
from decimal import Decimal


def bal(client, cid) -> Decimal:
    return Decimal(client.get(f"/api/customers/{cid}").json()["balance"])


def xyz_items(p):
    return [
        {"product_id": p["Mava"]["id"], "name_en": "Mava", "quantity": "20", "unit": "kg", "rate": "250"},
        {"product_id": p["Paneer"]["id"], "name_en": "Paneer", "quantity": "10", "unit": "kg", "rate": "100"},
        {"product_id": p["Dahi"]["id"], "name_en": "Dahi", "quantity": "30", "unit": "kg", "rate": "100"},
        {"product_id": p["Ghee"]["id"], "name_en": "Ghee", "quantity": "5", "unit": "kg", "rate": "800"},
    ]


# 1. Creating a customer
def test_create_customer(client):
    r = client.post("/api/customers", json={"name": "Sharma Sweets", "phone": "+91 98765-43210"})
    assert r.status_code == 201
    c = r.json()
    assert c["name"] == "Sharma Sweets" and c["phone"] == "+919876543210" and Decimal(c["balance"]) == 0
    assert client.post("/api/customers", json={"name": "sharma sweets"}).status_code == 409  # duplicate name
    assert [x["name"] for x in client.get("/api/customers?q=sharma").json()] == ["Sharma Sweets"]


def test_customer_opening_balance_and_deactivate(client):
    c = client.post("/api/customers", json={"name": "Old Party", "opening_balance": "1500"}).json()
    assert Decimal(c["balance"]) == 1500
    r = client.put(f"/api/customers/{c['id']}", json={"name": "Old Party", "is_active": False})
    assert r.json()["is_active"] is False
    assert all(x["id"] != c["id"] for x in client.get("/api/customers").json())


# 2. Adding a product
def test_add_product(client):
    r = client.post("/api/products", json={"name_en": "Lassi", "name_hi": "लस्सी", "aliases": ["Lassi ", "लस्सी"],
                                           "unit": "litre", "default_rate": "40"})
    assert r.status_code == 201, r.text
    assert r.json()["aliases"] == ["lassi", "लस्सी"]
    # new product is immediately understood by the parser — no code change needed
    parsed = client.post("/api/billing/parse", json={"text": "XYZ\nlassi 10 ltr"}).json()
    assert parsed["items"][0]["name_en"] == "Lassi" and Decimal(parsed["items"][0]["amount"]) == 400


# 3, 4, 7 + the required XYZ scenario
def test_xyz_scenario(client, products, xyz, key):
    r = client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                           "items": xyz_items(products), "payment_amount": "9000"})
    assert r.status_code == 201, r.text
    inv = r.json()
    assert [Decimal(i["amount"]) for i in inv["items"]] == [5000, 1000, 3000, 4000]  # item totals
    assert Decimal(inv["subtotal"]) == 13000
    assert Decimal(inv["previous_balance"]) == 0
    assert Decimal(inv["payment_received"]) == 9000
    assert Decimal(inv["balance_after"]) == 4000
    assert bal(client, xyz["id"]) == 4000
    assert "Baaki: ₹4,000" in inv["whatsapp_message"] and "Total Bill: ₹13,000" in inv["whatsapp_message"]

    p = client.post("/api/payments", json={"idempotency_key": key(), "customer_id": xyz["id"], "amount": "2000"})
    assert p.status_code == 201 and Decimal(p.json()["balance_after"]) == 2000
    assert bal(client, xyz["id"]) == 2000

    led = client.get(f"/api/customers/{xyz['id']}/ledger").json()
    assert [(e["entry_type"], e["debit"], e["credit"], e["running_balance"]) for e in led["entries"]] == [
        ("invoice", "13000.00", "0.00", "13000.00"),
        ("payment", "0.00", "9000.00", "4000.00"),
        ("payment", "0.00", "2000.00", "2000.00"),
    ]
    assert Decimal(led["customer"]["total_purchases"]) == 13000
    assert Decimal(led["customer"]["total_payments"]) == 11000


def test_server_recomputes_amounts_with_decimals(client, products, xyz, key):
    items = [{"product_id": products["Paneer"]["id"], "name_en": "Paneer", "quantity": "2.345", "unit": "kg",
              "rate": "333.33"}]
    inv = client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"], "items": items}).json()
    assert inv["items"][0]["amount"] == "781.66"  # 2.345 * 333.33 = 781.65885 -> half-up to paise
    assert inv["subtotal"] == "781.66"


# 5 + 6. Partial and multiple Jama
def test_partial_and_multiple_payments(client, products, xyz, key):
    client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                       "items": xyz_items(products)[:1]})  # 5000
    for amt in ("2000", "1000", "500.50"):
        assert client.post("/api/payments", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                                  "amount": amt}).status_code == 201
    assert bal(client, xyz["id"]) == Decimal("1499.50")
    assert len(client.get(f"/api/payments?customer_id={xyz['id']}").json()) == 3


def test_payment_validation(client, xyz, key):
    r = client.post("/api/payments", json={"idempotency_key": key(), "customer_id": xyz["id"], "amount": "0"})
    assert r.status_code == 422
    r = client.post("/api/payments", json={"idempotency_key": key(), "customer_id": 9999, "amount": "10"})
    assert r.status_code == 404


# 8. Customer-specific rates
def test_customer_specific_rates(client, products, xyz):
    mava = products["Mava"]
    assert Decimal(mava["default_rate"]) == 280
    r = client.put(f"/api/customers/{xyz['id']}/rates", json=[{"product_id": mava["id"], "rate": "260"}])
    assert r.status_code == 200
    parsed = client.post("/api/billing/parse", json={"text": "XYZ\nmava 10kg\npaneer 1kg"}).json()
    assert parsed["customer"]["id"] == xyz["id"]
    mava_line, paneer_line = parsed["items"]
    assert (mava_line["rate"], mava_line["rate_source"], mava_line["amount"]) == ("260.00", "customer", "2600.00")
    assert (paneer_line["rate"], paneer_line["rate_source"]) == ("320.00", "default")
    # a typed rate always wins
    typed = client.post("/api/billing/parse", json={"text": "XYZ\nmava 10kg @250"}).json()
    assert typed["items"][0]["rate_source"] == "typed" and typed["items"][0]["amount"] == "2500.00"


def test_remember_rates_from_bill(client, products, xyz, key):
    client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                       "items": xyz_items(products), "remember_rates": True})
    rates = {r["product_name"]: r["customer_rate"] for r in client.get(f"/api/customers/{xyz['id']}/rates").json()}
    assert rates["Mava"] == "250.00" and rates["Ghee"] == "800.00" and rates["Milk"] is None


# 9. Overpayment -> customer credit (advance)
def test_overpayment_becomes_advance(client, products, xyz, key):
    inv = client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                             "items": xyz_items(products)[:2], "payment_amount": "10000"}).json()
    assert Decimal(inv["balance_after"]) == -4000  # 6000 bill, 10000 paid
    assert "Advance: ₹4,000" in inv["whatsapp_message"]
    nxt = client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                             "items": xyz_items(products)[2:3]}).json()  # 3000
    assert Decimal(nxt["previous_balance"]) == -4000 and Decimal(nxt["balance_after"]) == -1000
    dash = client.get("/api/dashboard").json()
    assert Decimal(dash["total_advance"]) == 1000 and Decimal(dash["total_outstanding"]) == 0


# 10. Invoice cancellation via reversal (never delete)
def test_invoice_cancellation(client, products, xyz, key):
    inv = client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                             "items": xyz_items(products), "payment_amount": "9000"}).json()
    r = client.post(f"/api/invoices/{inv['id']}/cancel", json={"reason": "Wrong customer"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    # bill reversed, the 9000 cash actually received remains as advance
    assert bal(client, xyz["id"]) == -9000
    types = [e["entry_type"] for e in client.get(f"/api/customers/{xyz['id']}/ledger").json()["entries"]]
    assert types == ["invoice", "payment", "invoice_reversal"]
    assert client.post(f"/api/invoices/{inv['id']}/cancel", json={"reason": "again"}).status_code == 400
    assert client.get(f"/api/invoices/{inv['id']}").json()["invoice_number"] == inv["invoice_number"]  # still exists
    # cancelled bills excluded from sales
    assert Decimal(client.get("/api/dashboard").json()["today_sales"]) == 0


def test_void_payment(client, products, xyz, key):
    client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"], "items": xyz_items(products)})
    p = client.post("/api/payments", json={"idempotency_key": key(), "customer_id": xyz["id"], "amount": "3000"}).json()
    assert bal(client, xyz["id"]) == 10000
    r = client.post(f"/api/payments/{p['id']}/void", json={"reason": "entered twice"})
    assert r.json()["status"] == "void" and bal(client, xyz["id"]) == 13000
    assert client.post(f"/api/payments/{p['id']}/void", json={"reason": "x2"}).status_code == 400


# duplicate protection
def test_idempotent_invoice_and_payment(client, products, xyz, key):
    k = key()
    body = {"idempotency_key": k, "customer_id": xyz["id"], "items": xyz_items(products), "payment_amount": "100"}
    a = client.post("/api/invoices", json=body)
    b = client.post("/api/invoices", json=body)  # double tap / network retry
    assert a.status_code == 201 and b.status_code == 200 and a.json()["id"] == b.json()["id"]
    pk = key()
    p1 = client.post("/api/payments", json={"idempotency_key": pk, "customer_id": xyz["id"], "amount": "50"})
    p2 = client.post("/api/payments", json={"idempotency_key": pk, "customer_id": xyz["id"], "amount": "50"})
    assert p1.json()["id"] == p2.json()["id"]
    assert bal(client, xyz["id"]) == Decimal("13000") - 100 - 50
    dup = client.post("/api/billing/duplicate-check", json={"customer_id": xyz["id"], "subtotal": "13000"}).json()
    assert dup["duplicate"] is True and dup["invoice_number"] == a.json()["invoice_number"]


def test_invoice_numbering(client, products, xyz, key):
    nums = [client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                               "invoice_date": d, "items": xyz_items(products)[:1]}).json()["invoice_number"]
            for d in ("2026-12-01", "2026-12-02", "2027-04-01")]
    assert nums == ["INV/26-27/0001", "INV/26-27/0002", "INV/27-28/0001"]


def test_invoice_validation(client, products, xyz, key):
    bad = [{"product_id": products["Mava"]["id"], "name_en": "Mava", "quantity": "0", "unit": "kg", "rate": "10"}]
    assert client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                              "items": bad}).status_code == 422
    assert client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                              "items": []}).status_code == 422


def test_auth_required(client):
    client.headers.pop("Authorization")
    assert client.get("/api/customers").status_code == 401
    assert client.post("/api/auth/login", json={"username": "owner", "password": "wrong"}).status_code == 401


def test_reports_and_exports(client, products, xyz, key):
    client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                       "items": xyz_items(products), "payment_amount": "9000"})
    for kind in ("sales", "customer-sales", "customer-outstanding", "product-sales", "payments"):
        r = client.get(f"/api/reports/{kind}")
        assert r.status_code == 200, kind
    sales = client.get("/api/reports/sales?group=month").json()
    assert Decimal(str(sales["totals"]["sales"])) == 13000
    prod = {r["product"]: r for r in client.get("/api/reports/product-sales").json()["rows"]}
    assert Decimal(str(prod["Ghee"]["amount"])) == 4000
    out = client.get("/api/reports/customer-outstanding").json()
    assert Decimal(str(out["rows"][0]["balance"])) == 4000
    csv = client.get("/api/reports/customer-sales?format=csv")
    assert csv.status_code == 200 and "XYZ" in csv.content.decode("utf-8-sig")
    xl = client.get("/api/reports/payments?format=xlsx")
    assert xl.status_code == 200 and xl.content[:2] == b"PK"


def test_dashboard(client, products, xyz, key):
    client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"],
                                       "items": xyz_items(products), "payment_amount": "9000"})
    d = client.get("/api/dashboard").json()
    assert Decimal(d["today_sales"]) == 13000 and Decimal(d["today_payments"]) == 9000
    assert d["today_invoices"] == 1 and Decimal(d["total_outstanding"]) == 4000
    assert d["pending_customers"][0]["name"] == "XYZ" and len(d["recent_invoices"]) == 1


def test_audit_log_written(client, db, products, xyz, key):
    from app.models import AuditLog
    client.post("/api/invoices", json={"idempotency_key": key(), "customer_id": xyz["id"], "items": xyz_items(products)})
    db.expire_all()
    actions = {(a.action, a.entity) for a in db.query(AuditLog).all()}
    assert {("create", "customer"), ("create", "invoice"), ("login", "user")} <= actions
