from functools import wraps
from flask import request, jsonify, g
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from config import Config
from db import get_db_connection


def _serializer():
    return URLSafeTimedSerializer(Config.SECRET_KEY, salt="lms-auth-token")


def create_token(user_id: str, role: str) -> str:
    return _serializer().dumps({"id": user_id, "role": role})


def verify_token(token: str):
    if not token:
        return None
    try:
        return _serializer().loads(token, max_age=Config.TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None


def public_user(row: dict) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "department": row["department"] or "",
        "registerNumber": row["register_number"] or "",
        "phone": row["phone"] or "",
        "year": row["year"] or "",
    }


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        token = auth_header.replace("Bearer ", "", 1).strip()
        payload = verify_token(token)
        if not payload:
            return jsonify({"message": "Please log in again"}), 401

        conn = get_db_connection()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE id = %s", (payload["id"],))
            user = cursor.fetchone()
            cursor.close()
        finally:
            conn.close()

        if not user:
            return jsonify({"message": "Please log in again"}), 401

        g.user = user
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if g.user["role"] != "ADMIN":
            return jsonify({"message": "Admin only"}), 403
        return fn(*args, **kwargs)

    return wrapper
