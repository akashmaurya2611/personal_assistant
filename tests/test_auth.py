from models import User
from tests.conftest import extract_csrf_token


def test_index_redirects_to_login_when_logged_out(client):
    resp = client.get("/")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_register_valid_user(client, app):
    resp = client.post(
        "/register",
        data={"username": "  bob  ", "password": "password123"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Registration successful" in resp.data
    assert User.query.filter_by(username="bob").first() is not None


def test_register_rejects_short_username_or_password(client):
    resp = client.post(
        "/register",
        data={"username": "ab", "password": "password123"},
        follow_redirects=True,
    )
    assert b"at least 3 characters" in resp.data

    resp = client.post(
        "/register",
        data={"username": "charlie", "password": "123"},
        follow_redirects=True,
    )
    assert b"at least 6 characters" in resp.data


def test_register_rejects_duplicate_username(client, user):
    resp = client.post(
        "/register",
        data={"username": "alice", "password": "password123"},
        follow_redirects=True,
    )
    assert b"Username already exists" in resp.data


def test_login_and_logout_post_only(client, user):
    resp = client.post(
        "/login",
        data={"username": "alice", "password": "wrong"},
        follow_redirects=True,
    )
    assert b"Invalid credentials" in resp.data

    resp = client.post(
        "/login",
        data={"username": "alice", "password": "secret123"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "/home" in resp.headers["Location"]

    # GET /logout should no longer be allowed
    assert client.get("/logout").status_code == 405

    resp = client.post("/logout", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    assert client.get("/home").status_code == 302


def test_csrf_protection_enforced(csrf_app):
    client = csrf_app.test_client()
    # Missing CSRF token must be rejected
    resp = client.post("/login", data={"username": "alice", "password": "secret123"})
    assert resp.status_code == 400

    # Valid CSRF token succeeds in passing CSRF check
    login_page = client.get("/login")
    token = extract_csrf_token(login_page.data)
    resp = client.post(
        "/login",
        data={"username": "alice", "password": "wrong", "csrf_token": token},
    )
    assert resp.status_code == 200
    assert b"Invalid credentials" in resp.data
