"""WASTE2WORTH AI Flask Application Entrypoint."""

from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

# Ensure project root is on sys.path when invoked via `python backend/app.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database import check_database_health, initialize_database
from backend.routes.auth_routes import auth_bp
from backend.routes.dashboard_routes import dashboard_bp
from backend.routes.industry_routes import industry_bp
from backend.routes.matching_routes import matching_bp
from backend.routes.waste_routes import waste_bp

FRONTEND_DIR = PROJECT_ROOT / "frontend"


def create_app(auto_init_db: bool = True) -> Flask:
    """Create and configure the WASTE2WORTH AI Flask application."""
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    else:
        load_dotenv()

    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path="",
    )

    secret_key = os.getenv("SECRET_KEY", "waste2worth-dev-fallback-key-set-in-env")
    app.config.update(
        SECRET_KEY=secret_key,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        JSON_SORT_KEYS=False,
    )
    CORS(app, supports_credentials=True)

    # Register REST API Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(industry_bp)
    app.register_blueprint(waste_bp)
    app.register_blueprint(matching_bp)
    app.register_blueprint(dashboard_bp)

    if auto_init_db:
        try:
            initialize_database(force_reset=False, seed_data=True)
        except Exception as exc:
            app.logger.warning("Database auto-initialization skipped or failed: %s", exc)

    @app.get("/api/health")
    def health():
        db_status = check_database_health()
        status_code = 200 if db_status.get("connected") else 503
        return jsonify({"service": "WASTE2WORTH AI", "database": db_status}), status_code

    @app.get("/")
    def serve_index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/pages/<path:filename>")
    def serve_page(filename: str):
        return send_from_directory(FRONTEND_DIR / "pages", filename)

    @app.errorhandler(404)
    def handle_404(err):
        return jsonify({"error": "Requested resource or endpoint not found."}), 404

    @app.errorhandler(405)
    def handle_405(err):
        return jsonify({"error": "HTTP method not allowed for this endpoint."}), 405

    @app.errorhandler(500)
    def handle_500(err):
        return jsonify({"error": "Internal server error occurred."}), 500

    return app


if __name__ == "__main__":
    application = create_app(auto_init_db=True)
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    application.run(host=host, port=port, debug=debug)
