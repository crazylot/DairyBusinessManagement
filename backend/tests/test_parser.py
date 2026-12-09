"""11. Parsing Hinglish product descriptions (pure unit tests, no database)."""
from decimal import Decimal as D

import pytest

from app.services.parser import ProductRef, parse_bill, rank_customers

P = [
    ProductRef(1, "Mava", "मावा", ["mawa", "khoya", "khowa", "खोया"], "kg", D(280)),
    ProductRef(2, "Paneer", "पनीर", ["panir"], "kg", D(320)),
    ProductRef(3, "Dahi", "दही", ["curd", "dahee"], "kg", D(70)),
    ProductRef(4, "Ghee", "घी", ["ghi", "desi ghee"], "kg", D(600)),
    ProductRef(5, "Milk", "दूध", ["doodh", "dudh"], "litre", D(60)),
]


def items(r):
    return [(i.product.name_en, i.quantity, i.unit, i.rate) for i in r.items]


def test_multiline_example_from_spec():
    r = parse_bill("XYZ\nMava 20kg 250 rate\nPaneer 10kg 100 rate\nDahi 30kg 100 rate\nGhee 5kg 800 rate", P)
    assert r.customer_text == "XYZ"
    assert items(r) == [("Mava", D(20), "kg", D(250)), ("Paneer", D(10), "kg", D(100)),
                        ("Dahi", D(30), "kg", D(100)), ("Ghee", D(5), "kg", D(800))]
    assert r.payment_amount == 0 and not r.warnings


def test_single_line_with_slashes_and_jama():
    r = parse_bill("XYZ - Mava 20 kilo @250 / Paneer 10 kilo @100 / 9000 Jama", P)
    assert r.customer_text == "XYZ"
    assert items(r) == [("Mava", D(20), "kg", D(250)), ("Paneer", D(10), "kg", D(100))]
    assert r.payment_amount == D(9000)


def test_slash_separated_spec_format():
    r = parse_bill("Customer: XYZ\n\nMava 20kg 250 rate /\nPaneer 10kg 100 rate /\nDahi 30kg 100 rate /\nGhee 5kg 800 rate", P)
    assert r.customer_text == "XYZ" and len(r.items) == 4 and sum(i.quantity * i.rate for i in r.items) == 13000


def test_devanagari_text_digits_and_units():
    r = parse_bill("ग्राहक: शर्मा जी\nखोया २० किलो २५० रेट\nघी 5 kg x 800\nजमा ९,०००", P)
    assert r.customer_text == "शर्मा"
    assert items(r) == [("Mava", D(20), "kg", D(250)), ("Ghee", D(5), "kg", D(800))]
    assert r.payment_amount == D(9000)


@pytest.mark.parametrize("line,qty,rate", [
    ("Mava 20kg 250 rate", 20, 250), ("Mava 20 kilo @250", 20, 250), ("mawa rate 250 20 kg", 20, 250),
    ("Khoya 20 किलो @ 250", 20, 250), ("mava 20kg 250/kg", 20, 250), ("mava 20 x 250", 20, 250),
    ("mava 20 kg rs 250", 20, 250), ("mava 20kg ₹250", 20, 250), ("MAVA 20KG 250 RATE", 20, 250),
    ("mava 20 250", 20, 250), ("mava 20 rate 250", 20, 250), ("mava 2.5kg @ 300", D("2.5"), 300),
    ("mava 20kg = 5000", 20, 250), ("mava 20kg bhav 250", 20, 250), ("mava 20kg 250/-", 20, 250),
])
def test_quantity_and_rate_variations(line, qty, rate):
    r = parse_bill("XYZ\n" + line, P)
    assert items(r) == [("Mava", D(qty), "kg", D(rate))], (line, items(r))


@pytest.mark.parametrize("line,amount,mode", [
    ("9000 Jama", 9000, "cash"), ("jama 9000", 9000, "cash"), ("जमा 9000", 9000, "cash"),
    ("payment received 9,000", 9000, "cash"), ("9000 upi se mila", 9000, "upi"), ("Rs 1,00,000 jama", 100000, "cash"),
    ("online 2500 received", 2500, "upi"),
])
def test_jama_variations(line, amount, mode):
    r = parse_bill("XYZ\nmava 1kg\n" + line, P)
    assert r.payment_amount == D(amount) and r.payment_mode == mode


def test_rate_missing_left_for_catalogue():
    r = parse_bill("XYZ\nmava 20kg", P)
    assert items(r) == [("Mava", D(20), "kg", None)]


def test_gram_and_ml_conversion():
    r = parse_bill("XYZ\nmawa 500 gram\ndoodh 750 ml", P)
    assert items(r) == [("Mava", D("0.5"), "kg", None), ("Milk", D("0.75"), "litre", None)]


def test_run_on_line_with_typo_and_glued_jama():
    r = parse_bill("Ramesh Dairy Mava 20kg rate 250 panner 2 kg 300 doodh 5 ltr 9000 jama", P)
    assert r.customer_text == "Ramesh Dairy"
    assert items(r) == [("Mava", D(20), "kg", D(250)), ("Paneer", D(2), "kg", D(300)), ("Milk", D(5), "litre", None)]
    assert r.payment_amount == D(9000)
    assert any("Guessed" in w for w in r.items[1].warnings)


def test_longest_alias_wins():
    r = parse_bill("XYZ\ndesi ghee 2kg 700", P)
    assert items(r) == [("Ghee", D(2), "kg", D(700))]


def test_unknown_line_reported_not_guessed():
    r = parse_bill("XYZ\nmava 1kg 250\nbiscuit 4 packet", P)
    assert len(r.items) == 1 and r.unparsed == ["biscuit 4 packet"]
    assert any("Could not understand" in w for w in r.warnings)


def test_missing_quantity_is_flagged():
    r = parse_bill("XYZ\npaneer rate 300", P)
    assert r.items[0].quantity is None and "Quantity not found" in r.items[0].warnings


def test_payment_only():
    r = parse_bill("XYZ 5000 jama", P)
    assert r.payment_amount == D(5000) and not r.items


def test_customer_ranking():
    customers = [(1, "XYZ Traders"), (2, "Sharma Sweets"), (3, "Sharma Dairy"), (4, "Gupta")]
    assert rank_customers("sharma sweets", customers)[0][0] == 2
    assert rank_customers("xyz", customers)[0][0] == 1
    assert rank_customers("gupta ji", customers)[0][:2] == (4, "Gupta")
    assert rank_customers("zzz", customers) == []
