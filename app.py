import logging
import os

from flask import Flask
from flask_wtf.csrf import CSRFProtect

from config import Config, INSTANCE_DIR
from models import db, ensure_schema
from routes.assistant import assistant_bp
from routes.auth import auth_bp

csrf = CSRFProtect()


def create_app(config_class=Config) -> Flask:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )

    app = Flask(__name__, instance_path=INSTANCE_DIR)
    app.config.from_object(config_class)

    if not app.config.get("SECRET_KEY_FROM_ENV") and not app.config.get("TESTING"):
        logging.warning(
            "SECRET_KEY is not set in the environment; using a generated ephemeral key. "
            "Set SECRET_KEY in .env to keep sessions persistent across restarts."
        )

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(assistant_bp)

    with app.app_context():
        ensure_schema()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])