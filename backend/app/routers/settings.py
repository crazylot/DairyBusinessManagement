from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from ..audit import audit
from ..database import get_db
from ..deps import get_current_user, require_owner
from ..models import User
from ..schemas import BusinessSettingsIn, BusinessSettingsOut
from ..services.billing import get_business

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _out(bs) -> BusinessSettingsOut:
    o = BusinessSettingsOut.model_validate(bs)
    o.has_logo = bool(bs.logo_data)
    return o


@router.get("", response_model=BusinessSettingsOut)
def get_settings_(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    bs = get_business(db)
    db.commit()
    return _out(bs)


@router.put("", response_model=BusinessSettingsOut)
def update_settings(body: BusinessSettingsIn, db: Session = Depends(get_db), user: User = Depends(require_owner)):
    bs = get_business(db)
    for k, v in body.model_dump().items():
        setattr(bs, k, v)
    audit(db, user.id, "update", "business_settings", bs.id, **body.model_dump())
    db.commit()
    return _out(bs)


@router.post("/logo", response_model=BusinessSettingsOut)
async def upload_logo(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_owner)):
    if file.content_type not in ("image/png", "image/jpeg"):
        raise HTTPException(400, "Logo must be a PNG or JPG image")
    data = await file.read()
    if len(data) > 1_000_000:
        raise HTTPException(400, "Logo must be smaller than 1 MB")
    bs = get_business(db)
    bs.logo_data, bs.logo_mime = data, file.content_type
    audit(db, user.id, "update_logo", "business_settings", bs.id)
    db.commit()
    return _out(bs)


@router.delete("/logo", response_model=BusinessSettingsOut)
def delete_logo(db: Session = Depends(get_db), user: User = Depends(require_owner)):
    bs = get_business(db)
    bs.logo_data, bs.logo_mime = None, None
    db.commit()
    return _out(bs)


@router.get("/logo")
def get_logo(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    bs = get_business(db)
    if not bs.logo_data:
        raise HTTPException(404, "No logo")
    return Response(bs.logo_data, media_type=bs.logo_mime or "image/png")
