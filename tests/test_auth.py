from datetime import timedelta

from sqlalchemy import select

from src.core.config import settings
from src.core.security import hash_password, hash_token, verify_password
from src.models import AuthSession, User, UserRole
from src.models.ai_asset import utcnow

PASSWORD = "correct-horse-battery"
NEW_USER = {
    "username": "new.person",
    "full_name": "New Person",
    "role": "viewer",
    "password": "a-long-enough-password",
}


def make_user(session_factory, username="test.admin", role=UserRole.ADMIN, **extra):
    with session_factory() as db:
        db.add(
            User(
                username=username,
                full_name="Test Person",
                role=role,
                password_hash=hash_password(PASSWORD),
                **extra,
            )
        )
        db.commit()


def login(client, username="test.admin", password=PASSWORD):
    return client.post("/auth/login", json={"username": username, "password": password})


def token_for(client, username="test.admin"):
    return login(client, username).json()["access_token"]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_login_returns_token_and_user(client, session_factory):
    make_user(session_factory)
    response = login(client)
    body = response.json()
    assert response.status_code == 200
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "admin"
    assert "password_hash" not in body["user"]


def test_wrong_password_and_unknown_user_get_the_same_answer(client, session_factory):
    make_user(session_factory)
    wrong = login(client, password="not-the-password")
    unknown = login(client, username="nobody.here")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_me_requires_a_valid_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=bearer("made-up-token")).status_code == 401


def test_me_returns_the_logged_in_user(client, session_factory):
    make_user(session_factory)
    body = client.get("/auth/me", headers=bearer(token_for(client))).json()
    assert body["username"] == "test.admin"


def test_logout_ends_the_session(client, session_factory):
    make_user(session_factory)
    token = token_for(client)
    assert client.post("/auth/logout", headers=bearer(token)).status_code == 200
    assert client.get("/auth/me", headers=bearer(token)).status_code == 401


def test_expired_session_is_refused(client, session_factory):
    make_user(session_factory)
    token = token_for(client)
    with session_factory() as db:
        session = db.scalars(select(AuthSession)).one()
        session.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert client.get("/auth/me", headers=bearer(token)).status_code == 401


def test_token_is_stored_hashed(client, session_factory):
    make_user(session_factory)
    token = token_for(client)
    with session_factory() as db:
        stored = db.scalars(select(AuthSession)).one()
    assert stored.token_hash == hash_token(token)
    assert stored.token_hash != token


def test_account_locks_after_repeated_failures(client, session_factory):
    make_user(session_factory)
    for _ in range(settings.max_failed_logins):
        assert login(client, password="wrong-password-1").status_code == 401
    assert login(client).status_code == 401  # correct password, but locked


def test_inactive_user_cannot_log_in(client, session_factory):
    make_user(session_factory, is_active=False)
    assert login(client).status_code == 401


def test_password_hashes_are_salted_and_verifiable():
    first = hash_password(PASSWORD)
    second = hash_password(PASSWORD)
    assert first != second
    assert PASSWORD not in first
    assert verify_password(PASSWORD, first)
    assert not verify_password("different-password", first)
    assert not verify_password(PASSWORD, "garbage")


def test_only_admin_can_create_users(client, session_factory):
    make_user(session_factory, "test.admin", UserRole.ADMIN)
    make_user(session_factory, "test.analyst", UserRole.ANALYST)
    analyst = bearer(token_for(client, "test.analyst"))
    admin = bearer(token_for(client, "test.admin"))
    assert client.post("/users", json=NEW_USER).status_code == 401
    assert client.post("/users", json=NEW_USER, headers=analyst).status_code == 403
    created = client.post("/users", json=NEW_USER, headers=admin)
    assert created.status_code == 201
    assert "password" not in created.json()
    assert "password_hash" not in created.json()


def test_user_creation_rules(client, session_factory):
    make_user(session_factory)
    headers = bearer(token_for(client))
    short = dict(NEW_USER, password="short")
    assert client.post("/users", json=short, headers=headers).status_code == 422
    assert client.post("/users", json=NEW_USER, headers=headers).status_code == 201
    assert client.post("/users", json=NEW_USER, headers=headers).status_code == 409


def test_new_user_can_log_in(client, session_factory):
    make_user(session_factory)
    headers = bearer(token_for(client))
    client.post("/users", json=NEW_USER, headers=headers)
    response = login(client, "new.person", NEW_USER["password"])
    assert response.status_code == 200
