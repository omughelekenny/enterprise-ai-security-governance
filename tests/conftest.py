import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import src.models  # noqa: F401  (registers tables)
from src.core.security import hash_password
from src.database.database import Base, get_db
from src.main import app
from src.models import User, UserRole

# Test-only password for users that exist only in the temporary test database.
TEST_PASSWORD = "correct-horse-battery"


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


@pytest.fixture
def client(session_factory):
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def as_role(client, session_factory):
    """as_role("approver") -> login headers for a test user with that role."""
    cache = {}

    def headers_for(role: str) -> dict:
        if role not in cache:
            with session_factory() as db:
                db.add(
                    User(
                        username=f"test.{role}",
                        full_name=f"Test {role.title()}",
                        role=UserRole(role),
                        password_hash=hash_password(TEST_PASSWORD),
                    )
                )
                db.commit()
            response = client.post(
                "/auth/login",
                json={"username": f"test.{role}", "password": TEST_PASSWORD},
            )
            assert response.status_code == 200, response.text
            token = response.json()["access_token"]
            cache[role] = {"Authorization": f"Bearer {token}"}
        return cache[role]

    return headers_for


@pytest.fixture(autouse=True)
def _splunk_off(monkeypatch):
    """.env may hold a real Splunk token. Tests must never send anything."""
    from pydantic import SecretStr

    from src.core.config import settings

    monkeypatch.setattr(settings, "splunk_hec_url", "")
    monkeypatch.setattr(settings, "splunk_hec_token", SecretStr(""))
