import os
import sys

# Ensure backend directory is in Python path for Vercel & Gunicorn
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from db import init_db
from routes.auth_routes import auth_bp
from routes.letter_routes import letter_bp

FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "frontend"))

# Vercel filesystem is read-only except /tmp
BASE_UPLOAD = "/tmp" if os.environ.get("VERCEL") else BASE_DIR
UPLOAD_FOLDER = os.path.join(BASE_UPLOAD, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
CORS(app)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB max upload


def register_bp_smart(flask_app, blueprint):
    """Register blueprint cleanly whether routes already include /api or not."""
    probe = Flask(__name__)
    probe.register_blueprint(blueprint)
    has_api_prefix = any(
        rule.rule.startswith("/api")
        for rule in probe.url_map.iter_rules()
        if rule.endpoint != "static"
    )
    if has_api_prefix:
        flask_app.register_blueprint(blueprint)
    else:
        flask_app.register_blueprint(blueprint, url_prefix="/api")


register_bp_smart(app, auth_bp)
register_bp_smart(app, letter_bp)

# Initialize database & default accounts on startup
with app.app_context():
    init_db()


@app.route("/api/health")
def health_check():
    return jsonify({"status": "ok", "environment": "vercel" if os.environ.get("VERCEL") else "local"})


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.route("/")
def serve_index():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return send_from_directory(FRONTEND_DIR, "index.html")
    return send_from_directory(FRONTEND_DIR, "login.html")


@app.route("/<path:path>")
def serve_frontend(path):
    if path.startswith("api/"):
        return jsonify({"error": "API endpoint not found"}), 404

    file_path = os.path.join(FRONTEND_DIR, path)
    if os.path.isfile(file_path):
        return send_from_directory(FRONTEND_DIR, path)

    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return send_from_directory(FRONTEND_DIR, "index.html")
    return send_from_directory(FRONTEND_DIR, "login.html")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)