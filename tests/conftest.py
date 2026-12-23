import re

import pytest

from app import create_app
from config import TestingConfig
from models import User, db


class CsrfDisabledTestConfig(TestingConfig):
    WTF_CSRF_ENABLED = False


@pytest.fixture
def app():
    application = create_app(CsrfDisabledTestConfig)
    with application.app_context():
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def csrf_app():
    application = create_app(TestingConfig)
    with application.app_context():
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def user(app):
    u = User(username="alice")
    u.set_password("secret123")
    db.session.add(u)
    db.session.commit()
    return u


@pytest.fixture
def auth_client(client, user):
    client.post(
        "/login",
        data={"username": "alice", "password": "secret123"},
        follow_redirects=False,
    )
    return client


def extract_csrf_token(html: bytes) -> str:
    match = re.search(rb'name="csrf_token"\s+value="([^"]+)"', html)
    assert match is not None, "CSRF token not found in HTML response"
    return match.group(1).decode("utf-8")
