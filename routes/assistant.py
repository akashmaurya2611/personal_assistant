import logging
from typing import Optional

from flask import (
    Blueprint,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from commands import execute_command
from models import Chat, User, db
from services.voice import listen_and_transcribe, speak_async

assistant_bp = Blueprint("assistant", __name__)


def _get_current_user() -> Optional[User]:
    username = session.get("username")
    if not username:
        return None
    user_id = session.get("user_id")
    if user_id is not None:
        user = db.session.get(User, user_id)
        if user is not None:
            return user
    return User.query.filter_by(username=username).first()


def _unauthorized_json():
    return (
        jsonify({"response": "Unauthorized", "redirect": url_for("auth.login")}),
        401,
    )


@assistant_bp.route("/")
def index():
    if _get_current_user():
        return redirect(url_for("assistant.home"))
    return redirect(url_for("auth.login"))


@assistant_bp.route("/home")
def home():
    user = _get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("auth.login"))

    limit = current_app.config.get("MAX_CHAT_HISTORY", 100)
    recent_chats = (
        Chat.query.filter_by(user_id=user.id)
        .order_by(Chat.timestamp.desc(), Chat.id.desc())
        .limit(limit)
        .all()
    )
    recent_chats.reverse()

    return render_template("index.html", username=user.username, chat_history=recent_chats)


@assistant_bp.route("/listen", methods=["POST"])
def listen():
    if not _get_current_user():
        return _unauthorized_json()

    text, engine, error = listen_and_transcribe(
        duration=current_app.config.get("STT_DURATION", 5),
        sample_rate=current_app.config.get("STT_SAMPLE_RATE", 44100),
    )
    payload = {"text": text, "engine": engine}
    if error:
        payload["error"] = error
        return jsonify(payload), 503
    return jsonify(payload)


@assistant_bp.route("/process", methods=["POST"])
def process_command():
    user = _get_current_user()
    if not user:
        return _unauthorized_json()

    raw_command = request.form.get("command", "").strip()
    if not raw_command:
        return jsonify({"response": "Please enter a command."}), 400

    max_len = current_app.config.get("MAX_COMMAND_LENGTH", 1000)
    if len(raw_command) > max_len:
        return (
            jsonify({"response": f"Command is too long (max {max_len} characters)."}),
            400,
        )

    db.session.add(Chat(user_id=user.id, role="user", message=raw_command))
    db.session.commit()

    tts_enabled = current_app.config.get("ENABLE_TTS", True)
    tts_rate = current_app.config.get("TTS_RATE", 145)

    def _speak(text: str) -> None:
        speak_async(text, rate=tts_rate, enabled=tts_enabled)

    spoken_already = False

    def _speak_once(text: str) -> None:
        nonlocal spoken_already
        spoken_already = True
        _speak(text)

    try:
        response_text = execute_command(raw_command, user, speak_fn=_speak_once)
    except Exception:
        db.session.rollback()
        logging.exception("Command execution failed for command=%r", raw_command)
        response_text = "Sorry, something went wrong while executing that command."

    db.session.add(Chat(user_id=user.id, role="assistant", message=response_text))
    db.session.commit()

    if not spoken_already:
        _speak(response_text)

    return jsonify({"response": response_text})


@assistant_bp.route("/history/clear", methods=["POST"])
def clear_history():
    user = _get_current_user()
    if not user:
        return _unauthorized_json()

    Chat.query.filter_by(user_id=user.id).delete()
    db.session.commit()
    return jsonify({"response": "Chat history cleared."})
