from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..database import get_db
from ..deps import get_current_user
from ..models import Product, User
from ..schemas import ProductIn, ProductOut

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("", response_model=list[ProductOut])
def list_products(include_inactive: bool = False, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    q = select(Product).order_by(Product.sort_order, Product.name_en)
    if not include_inactive:
        q = q.where(Product.is_active.is_(True))
    return db.execute(q).scalars().all()


def _check_unique(db: Session, name: str, exclude_id: int | None = None):
    q = select(Product).where(func.lower(Product.name_en) == name.lower())
    if exclude_id:
        q = q.where(Product.id != exclude_id)
    if db.execute(q).first():
        raise HTTPException(409, f"Product '{name}' already exists")


@router.post("", response_model=ProductOut, status_code=201)
def create_product(body: ProductIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _check_unique(db, body.name_en)
    p = Product(**body.model_dump())
    db.add(p)
    db.flush()
    audit(db, user.id, "create", "product", p.id, **body.model_dump())
    db.commit()
    return p


@router.put("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, body: ProductIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    _check_unique(db, body.name_en, product_id)
    before = {"default_rate": str(p.default_rate), "is_active": p.is_active}
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    audit(db, user.id, "update", "product", p.id, before=before, after=body.model_dump())
    db.commit()
    return p
