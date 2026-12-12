import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import db
from app.main import app

SAMPLES = Path(__file__).resolve().parent.parent / "sample-data"


@pytest.fixture
def session_factory(monkeypatch):
    """テストごとにまっさらなDBを使う。

    既定はインメモリの SQLite。環境変数 TEST_DATABASE_URL があればそのDB（CIでは PostgreSQL）を使う。
    """
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        engine = db.make_engine(url)
        db.Base.metadata.drop_all(bind=engine)
    else:
        engine = db.create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db.init_db(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "SessionLocal", factory)
    return factory


@pytest.fixture
def client(session_factory, monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)

    def override():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[db.get_session] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def pos_bytes():
    return (SAMPLES / "pos_2026-12-week1.csv").read_bytes()


@pytest.fixture
def ec_bytes():
    return (SAMPLES / "ec_2026-12-week1.csv").read_bytes()
