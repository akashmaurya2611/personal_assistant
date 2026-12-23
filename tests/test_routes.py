from unittest.mock import patch

from models import Chat


def test_listen_requires_authentication(client):
    resp = client.post("/listen")
    assert resp.status_code == 401
    assert resp.get_json()["response"] == "Unauthorized"


def test_process_requires_authentication(client):
    resp = client.post("/process", data={"command": "hello"})
    assert resp.status_code == 401


def test_process_validates_empty_and_long_commands(auth_client):
    assert auth_client.post("/process", data={"command": "   "}).status_code == 400
    assert auth_client.post("/process", data={"command": "a" * 1001}).status_code == 400


def test_process_saves_roles_and_home_renders_history(auth_client, user):
    resp = auth_client.post("/process", data={"command": "hello"})
    assert resp.status_code == 200
    assert "Hello alice!" in resp.get_json()["response"]

    chats = Chat.query.filter_by(user_id=user.id).order_by(Chat.id.asc()).all()
    assert len(chats) == 2
    assert chats[0].role == "user"
    assert chats[0].message == "hello"
    assert chats[1].role == "assistant"
    assert "Hello alice!" in chats[1].message

    home = auth_client.get("/home")
    assert home.status_code == 200
    assert b"Hello alice!" in home.data


def test_clear_history(auth_client, user):
    auth_client.post("/process", data={"command": "tell me a joke"})
    assert Chat.query.filter_by(user_id=user.id).count() == 2

    resp = auth_client.post("/history/clear")
    assert resp.status_code == 200
    assert Chat.query.filter_by(user_id=user.id).count() == 0


def test_listen_returns_transcription_when_authenticated(auth_client):
    with patch(
        "routes.assistant.listen_and_transcribe",
        return_value=("what time is it", "sphinx", None),
    ):
        resp = auth_client.post("/listen")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["text"] == "what time is it"
        assert data["engine"] == "sphinx"


def test_listen_returns_503_when_voice_unavailable(auth_client):
    with patch(
        "routes.assistant.listen_and_transcribe",
        return_value=("", "none", "Voice dependencies not installed."),
    ):
        resp = auth_client.post("/listen")
        assert resp.status_code == 503
        assert "Voice dependencies" in resp.get_json()["error"]
