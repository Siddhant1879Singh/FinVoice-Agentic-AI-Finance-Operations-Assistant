"""Shared pytest fixtures using an isolated SQLite database per test module."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_finvoice.db")

from app.core.security import create_access_token
from app.database.base import Base
from app.database.models import User
from app.database.seed import seed_database
from app.database.session import get_db
from app.main import create_app


@pytest.fixture(scope="session")
def test_db_engine(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("db") / "finvoice_test.db"
    url = f"sqlite:///{db_file}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with TestingSession() as db:
        seed_database(db)
    return engine


@pytest.fixture()
def db_session(test_db_engine):
    TestingSession = sessionmaker(bind=test_db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client(db_session):
    app = create_app()

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def auth_headers_for_role(db_session, email: str) -> dict[str, str]:
    user = db_session.query(User).filter(User.email == email).one()
    token = create_access_token(user_id=user.id, email=user.email, role=user.role)
    return {"Authorization": f"Bearer {token}"}
