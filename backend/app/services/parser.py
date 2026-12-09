"""Deterministic, rule-based parser for Hinglish billing text.

Examples it understands:

    XYZ
    Mava 20kg 250 rate
    Paneer 10 kilo @100 / Dahi 30kg rate 100
    9000 Jama

    XYZ - Mava 20 kilo @250 / Paneer 10 kilo @100 / 9000 Jama
    Customer: Sharma ji, खोया २० किलो २५०, घी 5 kg x 800, जमा 9,000

It never touches the database: callers pass in the product catalogue, and the
result is *only a suggestion* that the user must confirm on screen.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from decimal import Decimal

from ..money import D, qty as q3

# ---------------------------------------------------------------- vocab
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
LETTER = r"a-zऀ-ॿ"
NB = rf"(?<![{LETTER}])"  # "not preceded by a letter"
NA = rf"(?![{LETTER}])"   # "not followed by a letter"
NUM = r"(\d+(?:\.\d+)?|\.\d+)"

UNIT_WORDS: dict[str, list[str]] = {
    "kg": ["kg", "kgs", "kilo", "kilos", "kilogram", "kilograms", "kgm", "किलो", "केजी", "कि.ग्रा", "किग्रा"],
    "g": ["g", "gm", "gms", "gram", "grams", "gr", "ग्राम"],
    "litre": ["l", "ltr", "ltrs", "lt", "lit", "litre", "litres", "liter", "liters", "लीटर", "लिटर", "ली"],
    "ml": ["ml", "mls", "एमएल"],
    "piece": ["pc", "pcs", "piece", "pieces", "nag", "नग", "पीस"],
    "packet": ["packet", "packets", "pkt", "pkts", "पैकेट"],
    "dozen": ["dozen", "dzn", "darjan", "दर्जन"],
}
UNIT_LOOKUP = {w: unit for unit, words in UNIT_WORDS.items() for w in words}
UNIT_RE = "|".join(sorted((re.escape(w) for w in UNIT_LOOKUP), key=len, reverse=True))

RATE_WORDS = ["rate", "rat", "ret", "bhav", "bhaw", "bhao", "भाव", "रेट", "dar", "दर", "rs", "rs.", "rupay", "rupaye",
              "rupees", "rupee", "रुपये", "रुपए", "रु", "रु.", "₹"]
RATE_RE = "|".join(sorted((re.escape(w) for w in RATE_WORDS), key=len, reverse=True))

PAYMENT_WORDS = ["jama", "jma", "jamaa", "जमा", "received", "recd", "rcvd", "receive", "payment", "paid", "mila",
                 "mile", "milaa", "diya", "diye", "diyaa", "प्राप्त", "मिला", "मिले", "दिया", "दिए", "bhugtan", "भुगतान"]
PAYMENT_RE = re.compile(NB + "(" + "|".join(sorted((re.escape(w) for w in PAYMENT_WORDS), key=len, reverse=True)) + ")" + NA)

MODE_WORDS = {
    "upi": ["upi", "gpay", "googlepay", "phonepe", "paytm", "online", "ऑनलाइन"],
    "bank": ["bank", "neft", "imps", "rtgs", "transfer", "बैंक"],
    "cheque": ["cheque", "check", "chq", "चेक"],
    "cash": ["cash", "nakad", "naqad", "nagad", "नकद", "कैश"],
}

CUSTOMER_PREFIX_RE = re.compile(
    r"^\s*(customer|cust|grahak|graahak|ग्राहक|party|पार्टी|name|naam|नाम)\s*(name)?\s*[:\-–=]\s*", re.IGNORECASE)
HONORIFIC_RE = re.compile(NB + r"(ji|jee|जी|sahab|saheb|साहब|bhai|भाई)" + NA + r"\s*$")

# words that must never be fuzzy-matched to a product name
STOP_WORDS = set(UNIT_LOOKUP) | {w.rstrip(".") for w in RATE_WORDS} | set(PAYMENT_WORDS) | {
    w for ws in MODE_WORDS.values() for w in ws} | {"and", "aur", "or", "total", "kul", "bill", "x", "per", "ka", "ki",
                                                    "ke", "se", "me", "mein", "को", "का", "की", "के", "और"}


# ---------------------------------------------------------------- types
@dataclass
class ProductRef:
    id: int
    name_en: str
    name_hi: str | None
    aliases: list[str]
    unit: str
    default_rate: Decimal


@dataclass
class ParsedItem:
    product: ProductRef | None
    quantity: Decimal | None
    unit: str | None
    rate: Decimal | None
    raw: str
    warnings: list[str] = field(default_factory=list)


@dataclass
class ParseResult:
    customer_text: str | None = None
    items: list[ParsedItem] = field(default_factory=list)
    payment_amount: Decimal = Decimal("0")
    payment_mode: str = "cash"
    unparsed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- helpers
def normalize(text: str) -> str:
    s = text.translate(DEVANAGARI_DIGITS).lower()
    s = s.replace("‍", "").replace("‌", "")
    s = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", s)          # 9,000 / 1,00,000 -> 9000 / 100000
    s = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", s)          # second pass for lakh grouping
    s = re.sub(r"(\d)\s*/-", r"\1", s)                     # 250/- -> 250
    # "250/kg", "250 per kg", "₹250/kilo" -> "@250"
    s = re.sub(rf"(?:₹\s*)?{NUM}\s*(?:/|per|प्रति)\s*(?:{UNIT_RE}){NA}", r"@\1", s)
    s = s.replace("×", " x ").replace("–", "-").replace("—", "-")
    return s


def _alias_table(products: list[ProductRef]) -> list[tuple[str, ProductRef]]:
    table: list[tuple[str, ProductRef]] = []
    for p in products:
        names = {p.name_en.lower().strip()}
        if p.name_hi:
            names.add(p.name_hi.strip())
        names.update(a.lower().strip() for a in p.aliases)
        table.extend((n, p) for n in names if n)
    table.sort(key=lambda t: len(t[0]), reverse=True)  # longest alias wins ("desi ghee" before "ghee")
    return table


def _find_products(seg: str, table: list[tuple[str, ProductRef]]) -> list[tuple[int, int, ProductRef]]:
    """Return non-overlapping (start, end, product) alias hits in the segment."""
    taken: list[tuple[int, int, ProductRef]] = []
    for alias, prod in table:
        for m in re.finditer(NB + re.escape(alias) + NA, seg):
            if any(m.start() < e and s < m.end() for s, e, _ in taken):
                continue
            taken.append((m.start(), m.end(), prod))
    taken.sort(key=lambda t: t[0])
    return taken


def _fuzzy_products(seg: str, table: list[tuple[str, ProductRef]],
                    taken: list[tuple[int, int, ProductRef]]) -> list[tuple[int, int, ProductRef, str]]:
    """Typo-tolerant matches ("panner" -> Paneer) for words not already matched exactly."""
    aliases = [a for a, _ in table]
    out = []
    for m in re.finditer(rf"[{LETTER}]+", seg):
        tok = m.group(0)
        if tok in STOP_WORDS or (tok.isascii() and len(tok) < 4) or len(tok) < 2:
            continue
        if any(m.start() < e and s < m.end() for s, e, _ in taken):
            continue
        close = difflib.get_close_matches(tok, aliases, n=1, cutoff=0.8)
        if close:
            prod = next(p for a, p in table if a == close[0])
            out.append((m.start(), m.end(), prod, tok))
    return out


def _take(pattern: str, s: str) -> tuple[Decimal | None, str]:
    """Find first match of pattern (group 1 = number), return number and string with match blanked out."""
    m = re.search(pattern, s)
    if not m:
        return None, s
    return D(m.group(1)), s[: m.start()] + " " * (m.end() - m.start()) + s[m.end():]


def _parse_numbers(rest: str) -> tuple[Decimal | None, str | None, Decimal | None, Decimal | None]:
    """Extract (quantity, unit, rate, amount) from a product segment with the product name removed."""
    rate, rest = _take(rf"@\s*(?:{RATE_RE})?\s*{NUM}", rest)
    if rate is None:
        rate, rest = _take(rf"{NB}(?:{RATE_RE})\s*[:=\-]?\s*{NUM}", rest)       # rate 250 / rs 250 / ₹250
    if rate is None:
        rate, rest = _take(rf"(?<![\d.]){NUM}\s*(?:{RATE_RE}){NA}", rest)       # 250 rate / 250 rs
    if rate is None:
        rate, rest = _take(rf"(?:{NB}x|\*)\s*{NUM}", rest)                    # 20 x 250

    amount, rest = _take(rf"=\s*(?:{RATE_RE})?\s*{NUM}", rest)                 # = 5000 (line total)

    quantity, unit = None, None
    m = re.search(rf"(?<![\d.]){NUM}\s*({UNIT_RE}){NA}", rest)
    if m:
        quantity, unit = D(m.group(1)), UNIT_LOOKUP[m.group(2)]
        rest = rest[: m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
    else:
        um = re.search(rf"{NB}({UNIT_RE}){NA}", rest)   # unit given without number attached: "kg 20"
        if um:
            unit = UNIT_LOOKUP[um.group(1)]

    plain = [D(n) for n in re.findall(rf"(?<![\d.]){NUM}(?![\d.])", rest)]
    if quantity is None and plain:
        quantity = plain.pop(0)
    if rate is None and plain:
        rate = plain.pop(0)
    if rate is None and amount is not None and quantity:
        rate = (amount / quantity).quantize(Decimal("0.01"))
    return quantity, unit, rate, amount


def convert_quantity(quantity: Decimal, from_unit: str | None, to_unit: str) -> tuple[Decimal, str, str | None]:
    """Convert e.g. 500 g -> 0.5 kg when the product is sold per kg. Returns (qty, unit, warning)."""
    if from_unit is None or from_unit == to_unit:
        return quantity, to_unit, None
    factors = {("g", "kg"): Decimal("0.001"), ("kg", "g"): Decimal("1000"),
               ("ml", "litre"): Decimal("0.001"), ("litre", "ml"): Decimal("1000"),
               ("dozen", "piece"): Decimal("12")}
    f = factors.get((from_unit, to_unit))
    if f is not None:
        return q3(quantity * f), to_unit, None
    return quantity, from_unit, f"Unit '{from_unit}' differs from product unit '{to_unit}' — please check rate"


def _detect_mode(seg: str) -> str | None:
    for mode, words in MODE_WORDS.items():
        if re.search(NB + "(" + "|".join(map(re.escape, words)) + ")" + NA, seg):
            return mode
    return None


def _clean_customer(text: str) -> str | None:
    t = CUSTOMER_PREFIX_RE.sub("", text).strip(" -:,.")
    t = HONORIFIC_RE.sub("", t).strip(" -:,.")
    return t or None


# ---------------------------------------------------------------- main
def parse_bill(text: str, products: list[ProductRef]) -> ParseResult:
    result = ParseResult()
    table = _alias_table(products)
    original_lines = [ln for ln in text.splitlines() if ln.strip()]
    if not original_lines:
        result.warnings.append("Nothing to read — please type the bill")
        return result

    # The customer name keeps its original casing, so read it from the raw first line.
    first_raw = original_lines[0]
    norm = normalize(text)

    segments: list[str] = []
    for li, line in enumerate(l for l in norm.splitlines() if l.strip()):
        if li == 0:
            pm = CUSTOMER_PREFIX_RE.match(line)
            # "XYZ - Mava 20kg ..." or "Customer: XYZ"
            head, sep, tail = (line.partition(":") if ":" in line else line.partition(" - "))
            if pm:
                rest = line[pm.end():]
                h2, s2, t2 = rest.partition(" - ") if " - " in rest else rest.partition(",")
                result.customer_text = _clean_customer(_raw_slice(first_raw, h2) or h2)
                line = t2 if s2 else ""
            elif sep and not re.search(r"\d", head) and not _find_products(head, table) \
                    and not PAYMENT_RE.search(head):
                result.customer_text = _clean_customer(_raw_slice(first_raw, head) or head)
                line = tail
        segments.extend(s for s in re.split(r"[/|;,\n]+", line) if s.strip())

    for idx, seg in enumerate(segments):
        seg = seg.strip(" .-")
        if not seg:
            continue
        hits = _find_products(seg, table)

        # ---- Jama glued onto a product line: "... doodh 2 ltr 9000 jama"
        if hits and PAYMENT_RE.search(seg):
            pm = re.search(rf"{NUM}\s*(?:rs\.?|₹|rupaye|रुपये)?\s*{PAYMENT_RE.pattern}|{PAYMENT_RE.pattern}\s*[:\-]?\s*(?:rs\.?|₹)?\s*{NUM}", seg)
            if pm:
                amt = pm.group(1) or pm.group(pm.lastindex)
                result.payment_amount += D(amt)
                result.payment_mode = _detect_mode(seg) or result.payment_mode
                seg = (seg[: pm.start()] + " " * (pm.end() - pm.start()) + seg[pm.end():])
                hits = _find_products(seg, table)

        # ---- payment (Jama) line
        if PAYMENT_RE.search(seg) and not hits:
            nums = [D(n) for n in re.findall(NUM, seg)]
            if nums:
                result.payment_amount += max(nums)
                result.payment_mode = _detect_mode(seg) or result.payment_mode
            else:
                result.unparsed.append(seg)
                result.warnings.append(f"Jama amount not found in: '{seg}'")
            continue

        # ---- product line(s), including typo-tolerant guesses
        fuzzy_notes: dict[int, str] = {}
        for s_, e_, prod, tok in _fuzzy_products(seg, table, hits):
            hits.append((s_, e_, prod))
            fuzzy_notes[s_] = f"Guessed '{tok}' as {prod.name_en} — please check"
        hits.sort(key=lambda t: t[0])

        if hits:
            # text before the first product in the very first segment may be the customer name
            prefix = seg[: hits[0][0]].strip(" -:")
            if idx == 0 and result.customer_text is None and prefix and not re.search(r"\d", prefix):
                result.customer_text = _clean_customer(_raw_slice(first_raw, prefix) or prefix)
            for k, (s, e, prod) in enumerate(hits):
                end = hits[k + 1][0] if k + 1 < len(hits) else len(seg)
                chunk = seg[s:end]
                rest = seg[e:end]
                quantity, unit, rate, _amount = _parse_numbers(rest)
                item = ParsedItem(product=prod, quantity=None, unit=prod.unit, rate=rate, raw=chunk.strip())
                if s in fuzzy_notes:
                    item.warnings.append(fuzzy_notes[s])
                if quantity is None or quantity <= 0:
                    item.warnings.append("Quantity not found")
                else:
                    item.quantity, item.unit, w = convert_quantity(q3(quantity), unit, prod.unit)
                    if w:
                        item.warnings.append(w)
                result.items.append(item)
            continue

        # ---- customer name (first wordy line without numbers)
        if result.customer_text is None and not re.search(r"\d", seg) and idx == 0:
            result.customer_text = _clean_customer(_raw_slice(first_raw, seg) or seg)
            continue

        result.unparsed.append(seg)
        result.warnings.append(f"Could not understand: '{seg}'")

    if not result.items and result.payment_amount == 0:
        result.warnings.append("No products or Jama found")
    return result


def _raw_slice(raw_line: str, normalized_part: str) -> str | None:
    """Recover original casing for a customer name from the raw first line."""
    part = normalized_part.strip()
    if not part:
        return None
    i = raw_line.lower().find(part)
    return raw_line[i: i + len(part)] if i >= 0 else None


# ---------------------------------------------------------------- customers
def _norm_name(s: str) -> str:
    s = s.lower().translate(DEVANAGARI_DIGITS)
    s = HONORIFIC_RE.sub("", s)
    return re.sub(r"[^a-z0-9ऀ-ॿ]+", " ", s).strip()


def score_customer(query: str, name: str) -> float:
    a, b = _norm_name(query), _norm_name(name)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ratio = difflib.SequenceMatcher(None, a, b).ratio()
    if b.startswith(a) or a.startswith(b):
        ratio = max(ratio, 0.9 if min(len(a), len(b)) >= 3 else 0.7)
    elif a in b.split() or any(w == a for w in b.split()):
        ratio = max(ratio, 0.8)
    return round(ratio, 3)


def rank_customers(query: str, customers: list[tuple[int, str]], limit: int = 5) -> list[tuple[int, str, float]]:
    scored = [(cid, name, score_customer(query, name)) for cid, name in customers]
    scored = [s for s in scored if s[2] >= 0.5]
    scored.sort(key=lambda t: t[2], reverse=True)
    return scored[:limit]
