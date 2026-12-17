"""CivicLens: Flask application entry point.

Serves the preserved static frontend and mounts all REST API routes,
initializing SQLite and seeding 220+ synthetic petitions on startup.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from flask import Flask, request, send_from_directory

from backend.config import DATABASE_PATH
from backend.routes import api_bp
from database.seed import seed_database


def create_app(db_path: Optional[Path] = None, auto_seed: bool = True) -> Flask:
    """Create and configure the CivicLens Flask application."""
    root_dir = Path(__file__).resolve().parent
    app = Flask(__name__, static_folder=str(root_dir), static_url_path="")

    if db_path is not None:
        import backend.config as cfg

        cfg.DATABASE_PATH = Path(db_path)

    if auto_seed:
        seed_database(target_count=220, db_path=db_path or DATABASE_PATH)

    app.register_blueprint(api_bp)

    @app.after_request
    def _add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Role, X-CivicLens-Client"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        return response

    @app.route("/api/<path:_subpath>", methods=["OPTIONS"])
    def _api_options(_subpath: str):
        return ("", 204)

    @app.get("/")
    def index():
        return send_from_directory(str(root_dir), "index.html")

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=port, debug=debug)
