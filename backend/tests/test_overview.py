"""Home timeline (/api/activity) and the segregated Reports overview (/api/reports/summary)."""
import datetime as dt
from decimal import Decimal

from app.money import today


def bill(client, key, cid, products, amount_kg, date=None, pay="0"):
    body = {"idempotency_key": key(), "customer_id": cid, "payment_amount": pay,
            "items": [{"product_id": products["Mava"]["id"], "name_en": "Mava", "quantity": str(amount_kg),
                       "unit": "kg", "rate": "100"}]}
    if date:
        body["invoice_date"] = date
    r = client.post("/api/invoices", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_activity_defaults_to_today_and_groups_by_day(client, products, xyz, key):
    t = today()
    old = (t - dt.timedelta(days=40)).isoformat()
    bill(client, key, xyz["id"], products, 10, pay="300")          # today: 1000 bill, 300 jama
    bill(client, key, xyz["id"], products, 5, date=old)             # 40 days ago: 500
    c = bill(client, key, xyz["id"], products, 2)                    # today, then cancelled
    client.post(f"/api/invoices/{c['id']}/cancel", json={"reason": "mistake"})

    today_view = client.get("/api/activity").json()
    assert len(today_view["days"]) == 1
    tot = today_view["totals"]
    assert Decimal(tot["sales"]) == 1000 and Decimal(tot["jama"]) == 300
    assert tot["bills"] == 1 and tot["jama_count"] == 1 and tot["cancelled"] == 1
    kinds = sorted((e["type"], e["status"]) for e in today_view["days"][0]["items"])
    assert kinds == [("bill", "cancelled"), ("bill", "final"), ("jama", "active")]

    since = (t - dt.timedelta(days=90)).isoformat()
    three_months = client.get(f"/api/activity?date_from={since}").json()
    assert [d["date"] for d in three_months["days"]] == [t.isoformat(), old]   # newest first
    assert Decimal(three_months["totals"]["sales"]) == 1500


def test_activity_rejects_bad_range(client):
    assert client.get("/api/activity?date_from=2026-12-09&date_to=2026-12-01").status_code == 400
    assert client.get("/api/activity?date_from=2020-01-01&date_to=2026-12-01").status_code == 400


def test_summary_keeps_sales_pending_and_advance_separate(client, products, key):
    a = client.post("/api/customers", json={"name": "Owes Money"}).json()
    b = client.post("/api/customers", json={"name": "Paid Ahead"}).json()
    client.post("/api/customers", json={"name": "Old Udhaar", "opening_balance": "700"})
    bill(client, key, a["id"], products, 30, pay="1000")            # a owes 2000
    bill(client, key, b["id"], products, 10, pay="1500")            # b has 500 advance

    s = client.get("/api/reports/summary").json()
    assert Decimal(s["period"]["sales"]) == 4000 and s["period"]["bills"] == 2
    assert Decimal(s["period"]["jama"]) == 2500
    assert s["period"]["days"] == 30 and len(s["daily"]) == 30
    bal = s["balances"]
    assert Decimal(bal["receivable"]) == 2700 and bal["receivable_customers"] == 2   # 2000 + 700 opening
    assert Decimal(bal["advance"]) == 500 and bal["advance_customers"] == 1
    assert Decimal(bal["net"]) == 2200
    assert [r["customer"] for r in s["top_pending"]] == ["Owes Money", "Old Udhaar"]
    assert s["advances"][0]["customer"] == "Paid Ahead" and Decimal(str(s["advances"][0]["balance"])) == 500

    pending = client.get("/api/reports/customer-outstanding").json()
    assert {r["customer"] for r in pending["rows"]} == {"Owes Money", "Old Udhaar"}
    adv = client.get("/api/reports/customer-advance").json()
    assert [r["customer"] for r in adv["rows"]] == ["Paid Ahead"]
    assert client.get("/api/reports/customer-advance?format=xlsx").content[:2] == b"PK"


def test_customer_edit_all_fields(client, xyz):
    r = client.put(f"/api/customers/{xyz['id']}", json={"name": "XYZ Sweets", "phone": "9123456789",
                                                       "address": "New Market", "notes": "Pays on Sunday",
                                                       "is_active": True})
    assert r.status_code == 200
    c = client.get(f"/api/customers/{xyz['id']}").json()
    assert (c["name"], c["phone"], c["address"], c["notes"]) == ("XYZ Sweets", "9123456789", "New Market", "Pays on Sunday")
