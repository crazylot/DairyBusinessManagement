"""Decimal helpers. All money math goes through here (never float)."""
import datetime as dt
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from .config import get_settings

PAISA = Decimal("0.01")
MILLI = Decimal("0.001")
ZERO = Decimal("0.00")


def D(value) -> Decimal:
    """Convert to Decimal safely (str() first so floats never leak precision errors)."""
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).replace(",", "").strip() or "0")
    except InvalidOperation as e:  # pragma: no cover - validated earlier
        raise ValueError(f"Invalid number: {value!r}") from e


def money(value) -> Decimal:
    return D(value).quantize(PAISA, rounding=ROUND_HALF_UP)


def qty(value) -> Decimal:
    return D(value).quantize(MILLI, rounding=ROUND_HALF_UP)


def line_amount(quantity, rate) -> Decimal:
    return money(D(quantity) * D(rate))


def today() -> dt.date:
    return dt.datetime.now(ZoneInfo(get_settings().timezone)).date()


def financial_year(d: dt.date) -> str:
    """Indian FY label, e.g. 2026-12-09 -> '26-27'."""
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"


def format_inr(value, symbol: bool = True) -> str:
    """Indian digit grouping: 1234567.5 -> ₹12,34,567.50 (drops .00)."""
    v = money(value)
    neg = v < 0
    v = abs(v)
    whole, frac = f"{v:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    s = whole if frac == "00" else f"{whole}.{frac}"
    s = ("₹" if symbol else "") + s
    return f"-{s}" if neg else s


def format_qty(value) -> str:
    v = qty(value).normalize()
    s = f"{v:f}"
    return s
