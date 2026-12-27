import logging

from flask import Blueprint, current_app, jsonify, redirect, render_template, request, session, url_for

from commands import execute_command
from models import Chat, User, db
from services.voice import listen_and_transcribe, speak_async

assistant_bp = Blueprint("assistant", __name__)


def _current_user() -> User | None:
    if "user_id" in session:
        user = db.session.get(User, session["user_id"])
        if user:
            return user
    username = session.get("username")
    return User.query.filter_by(username=username).first() if username else None


def _unauthorized():
    return jsonify({"response": "Unauthorized", "redirect": url_for("auth.login")}), 401


@assistant_bp.route("/")
def index():
    return redirect(url_for("assistant.home" if _current_user() else "auth.login"))


@assistant_bp.route("/home")
def home():
    user = _current_user()
    if not user:
        session.clear()
        return redirect(url_for("auth.login"))

    limit = current_app.config["MAX_CHAT_HISTORY"]
    chats = (
        Chat.query.filter_by(user_id=user.id)
        .order_by(Chat.timestamp.desc(), Chat.id.desc())
        .limit(limit)
        .all()
    )
    chats.reverse()
    return render_template("index.html", username=user.username, chat_history=chats)


@assistant_bp.route("/listen", methods=["POST"])
def listen():
    if not _current_user():
        return _unauthorized()

    text, engine, error = listen_and_transcribe(
        duration=current_app.config["STT_DURATION"],
        sample_rate=current_app.config["STT_SAMPLE_RATE"],
    )
    if error:
        return jsonify({"text": text, "engine": engine, "error": error}), 503
    return jsonify({"text": text, "engine": engine})


@assistant_bp.route("/process", methods=["POST"])
def process_command():
    user = _current_user()
    if not user:
        return _unauthorized()

    command = request.form.get("command", "").strip()
    if not command:
        return jsonify({"response": "Please enter a command."}), 400

    max_len = current_app.config["MAX_COMMAND_LENGTH"]
    if len(command) > max_len:
        return jsonify({"response": f"Command is too long (max {max_len} characters)."}), 400

    db.session.add(Chat(user_id=user.id, role="user", message=command))
    db.session.commit()

    rate = current_app.config["TTS_RATE"]
    enabled = current_app.config["ENABLE_TTS"]
    spoken = False

    def speak(text: str) -> None:
        nonlocal spoken
        spoken = True
        speak_async(text, rate=rate, enabled=enabled)

    try:
        reply = execute_command(command, user, speak_fn=speak)
    except Exception:
        db.session.rollback()
        logging.exception("Command failed: %r", command)
        reply = "Sorry, something went wrong while executing that command."

    db.session.add(Chat(user_id=user.id, role="assistant", message=reply))
    db.session.commit()

    if not spoken:
        speak_async(reply, rate=rate, enabled=enabled)

    return jsonify({"response": reply})


@assistant_bp.route("/history/clear", methods=["POST"])
def clear_history():
    user = _current_user()
    if not user:
        return _unauthorized()

    Chat.query.filter_by(user_id=user.id).delete()
    db.session.commit()
    return jsonify({"response": "Chat history cleared."})
