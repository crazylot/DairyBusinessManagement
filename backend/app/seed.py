"""First-run bootstrap: business settings row, admin user, default dairy products."""
import logging
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import BusinessSettings, Product, User
from .security import hash_password

log = logging.getLogger("dairy.seed")

# Starting rates are placeholders — the owner edits them in Settings > Products.
DEFAULT_PRODUCTS = [
    ("Mava", "मावा", ["mawa", "khoya", "khowa", "khoa", "खोया", "मावा"], "kg", "280", 10),
    ("Paneer", "पनीर", ["panir", "paneer", "pnr", "पनीर"], "kg", "320", 20),
    ("Dahi", "दही", ["curd", "dahee", "dahi", "dhai", "दही"], "kg", "70", 30),
    ("Ghee", "घी", ["ghi", "desi ghee", "ghee", "घी"], "kg", "600", 40),
    ("Milk", "दूध", ["doodh", "dudh", "dood", "milk", "दूध"], "litre", "60", 50),
    ("Cream", "मलाई", ["malai", "malayi", "cream", "मलाई"], "kg", "300", 60),
    ("Butter", "मक्खन", ["makhan", "makkhan", "maska", "butter", "मक्खन"], "kg", "500", 70),
]


def bootstrap(db: Session) -> None:
    s = get_settings()
    if db.execute(select(BusinessSettings)).first() is None:
        db.add(BusinessSettings(business_name="My Dairy", business_name_hi="मेरी डेयरी", invoice_prefix="INV"))
    if db.execute(select(User)).first() is None:
        if s.admin_password:
            db.add(User(username=s.admin_username, full_name=s.admin_full_name, role="owner",
                        password_hash=hash_password(s.admin_password)))
            log.warning("Created first owner account '%s'", s.admin_username)
        else:
            log.warning("No users exist. Set ADMIN_PASSWORD or run: python -m app.cli create-user")
    if s.seed_default_products and db.execute(select(Product)).first() is None:
        for en, hi, aliases, unit, rate, order in DEFAULT_PRODUCTS:
            db.add(Product(name_en=en, name_hi=hi, aliases=aliases, unit=unit, default_rate=Decimal(rate),
                           sort_order=order))
    db.commit()
