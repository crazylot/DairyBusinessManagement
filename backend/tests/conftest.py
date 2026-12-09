"""Test fixtures. Uses a fresh SQLite database per test by default.

Set TEST_DATABASE_URL=postgresql+psycopg://... to run the same suite against PostgreSQL.
"""
import os
import uuid

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db, make_engine
from app.main import app
from app.models import User
from app.security import hash_password
from app.seed import bootstrap


@pytest.fixture()
def engine():
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        eng = make_engine(url)
    else:
        from sqlalchemy import create_engine, event
        eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(eng, "connect")
        def _fk(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)


@pytest.fixture()
def db(engine):
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    s = Session()
    bootstrap(s)  # settings row + default products
    s.add(User(username="owner", full_name="Owner", role="owner", password_hash=hash_password("secret123")))
    s.commit()
    yield s
    s.close()


@pytest.fixture()
def client(db, engine):
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _get_db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "owner", "password": "secret123"})
        assert r.status_code == 200, r.text
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def key():
    return lambda: uuid.uuid4().hex


@pytest.fixture()
def products(client):
    return {p["name_en"]: p for p in client.get("/api/products").json()}


@pytest.fixture()
def xyz(client):
    r = client.post("/api/customers", json={"name": "XYZ", "phone": "9876543210", "address": "Sadar Bazar"})
    assert r.status_code == 201, r.text
    return r.json()
