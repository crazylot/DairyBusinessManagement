import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..database import get_db
from ..deps import get_current_user, require_owner
from ..models import User
from ..schemas import ChangePasswordIn, LoginIn, TokenOut, UserCreate, UserOut
from ..security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Simple in-memory brute-force protection: max 10 failed logins per IP per 15 minutes.
_failed: dict[str, list[float]] = defaultdict(list)
WINDOW, MAX_FAILS = 15 * 60, 10


def _check_rate(ip: str) -> None:
    now = time.time()
    _failed[ip] = [t for t in _failed[ip] if now - t < WINDOW]
    if len(_failed[ip]) >= MAX_FAILS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many wrong attempts. Try after 15 minutes.")


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "?"
    _check_rate(ip)
    user = db.execute(select(User).where(func.lower(User.username) == body.username.strip().lower())).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        _failed[ip].append(time.time())
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    _failed.pop(ip, None)
    audit(db, user.id, "login", "user", user.id)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is wrong")
    user.password_hash = hash_password(body.new_password)
    audit(db, user.id, "change_password", "user", user.id)
    db.commit()


@router.get("/users", response_model=list[UserOut])
def list_users(_: User = Depends(require_owner), db: Session = Depends(get_db)):
    return db.execute(select(User).where(User.is_active.is_(True)).order_by(User.id)).scalars().all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    if db.execute(select(User).where(func.lower(User.username) == body.username.lower())).first():
        raise HTTPException(409, "Username already taken")
    u = User(username=body.username, full_name=body.full_name, role=body.role, password_hash=hash_password(body.password))
    db.add(u)
    db.flush()
    audit(db, owner.id, "create", "user", u.id, username=u.username, role=u.role)
    db.commit()
    return u
