
import os
from flask import Flask
from .db import init_db


def create_app():
    app = Flask(__name__, instance_relative_config=True)

    os.makedirs(app.instance_path, exist_ok=True)

    app.config.update(
        SECRET_KEY=os.environ.get(
            "SECRET_KEY",
            "local-development-key-change-before-deployment"
        ),
        DATABASE=os.path.join(app.instance_path, "nexus.sqlite3"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )

    init_db(app)

    from .routes import bp
    app.register_blueprint(bp)

    return app
