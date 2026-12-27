"""Flask application factory for Workshop Machine Failure Forecaster."""

from __future__ import annotations

import logging
from pathlib import Path

from flask import Flask, Response, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from app.api.routes import api_bp
from app.config import BASE_DIR, get_config
from app.db import create_db_engine, create_session_factory

FRONTEND_DIR = BASE_DIR / "frontend"


def create_app(env_name: str | None = None) -> Flask:
    """Create and configure the Flask application serving REST API and static frontend."""
    cfg_cls = get_config(env_name)
    app = Flask(__name__, static_folder=None)
    app.config.from_object(cfg_cls)

    logging.basicConfig(
        level=logging.INFO if not app.config.get("DEBUG") else logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    # CORS configured strictly from environment variable
    origins = app.config.get("CORS_ALLOWED_ORIGINS", "*")
    allowed_origins = [o.strip() for o in origins.split(",") if o.strip()] if origins != "*" else "*"
    CORS(app, resources={r"/api/*": {"origins": allowed_origins}})

    # Attach SQLAlchemy engine and session factory (no schema mutation on startup)
    engine = create_db_engine(app.config["SQLALCHEMY_DATABASE_URI"])
    app.extensions["db_engine"] = engine
    app.extensions["db_session_factory"] = create_session_factory(engine)

    # Register REST API routes
    app.register_blueprint(api_bp)

    # Security headers on all responses
    @app.after_request
    def _security_headers(resp: Response) -> Response:
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if app.config.get("ENV") == "production" and not app.config.get("DEBUG"):
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "connect-src 'self';",
        )
        return resp

    # Centralized JSON error handlers for /api/* routes (no stack traces leaked)
    @app.errorhandler(413)
    def _too_large(_err: HTTPException):
        return jsonify({"error": f"Upload exceeds {app.config['MAX_UPLOAD_MB']} MB limit.", "status": 413}), 413

    @app.errorhandler(HTTPException)
    def _http_err(err: HTTPException):
        return jsonify({"error": err.description or err.name, "status": err.code or 500}), err.code or 500

    @app.errorhandler(Exception)
    def _unexpected_err(_err: Exception):
        app.logger.exception("Unhandled server exception")
        return jsonify({"error": "Internal server error.", "status": 500}), 500

    # Serve static Stage 6 frontend directly (zero CORS friction locally & on Render)
    @app.get("/")
    def serve_index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/pages/<path:filename>")
    def serve_page(filename: str):
        return send_from_directory(FRONTEND_DIR / "pages", filename)

    @app.get("/assets/<path:filename>")
    def serve_asset(filename: str):
        return send_from_directory(FRONTEND_DIR / "assets", filename)

    return app
