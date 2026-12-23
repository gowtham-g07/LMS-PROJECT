import re
from flask import Blueprint, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_db_connection
from auth import create_token, public_user, login_required, admin_required

auth_bp = Blueprint("auth", __name__)


def clean(val, max_len: int) -> str:
    return str("" if val is None else val).strip()[:max_len]


@auth_bp.post("/register")
def register():
    body = request.get_json(silent=True) or {}
    name = clean(body.get("name"), 60)
    email = clean(body.get("email"), 100).lower()
    password = str(body.get("password") or "")
    department = clean(body.get("department"), 60)
    register_number = clean(body.get("registerNumber"), 30).upper()
    phone = clean(body.get("phone"), 10)
    year = clean(body.get("year"), 20) or "I Year"

    if not name or not email or not password or not department or not register_number or not phone:
        return jsonify({"message": "All fields are required"}), 400
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"message": "Invalid email address"}), 400
    if len(password) < 6:
        return jsonify({"message": "Password must be at least 6 characters"}), 400
    if not re.match(r"^\d{10}$", phone):
        return jsonify({"message": "Phone number must be 10 digits"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            cursor.close()
            return jsonify({"message": "Email is already registered"}), 409

        cursor.execute("SELECT id FROM users WHERE id LIKE 'S%' ORDER BY id DESC LIMIT 1")
        last = cursor.fetchone()
        next_num = int(last["id"][1:]) + 1 if last and last["id"][1:].isdigit() else 1
        new_id = f"S{next_num:03d}"

        cursor.execute(
            """
            INSERT INTO users (id, name, email, password_hash, role, department, register_number, phone, year)
            VALUES (%s, %s, %s, %s, 'STUDENT', %s, %s, %s, %s)
            """,
            (new_id, name, email, generate_password_hash(password), department, register_number, phone, year),
        )
        conn.commit()
        cursor.execute("SELECT * FROM users WHERE id = %s", (new_id,))
        user = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()

    token = create_token(user["id"], user["role"])
    return jsonify({"token": token, "user": public_user(user)}), 201


@auth_bp.post("/login")
def login():
    body = request.get_json(silent=True) or {}
    email = clean(body.get("email"), 100).lower()
    password = str(body.get("password") or "")
    role = clean(body.get("role"), 20).upper()

    if not email or not password:
        return jsonify({"message": "Email and password are required"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"message": "Invalid email or password"}), 401
    if role and user["role"] != role:
        return jsonify({"message": f"This account is not a {role.lower()} account"}), 403

    token = create_token(user["id"], user["role"])
    return jsonify({"token": token, "user": public_user(user)}), 200


@auth_bp.post("/logout")
def logout():
    return jsonify({"ok": True}), 200


@auth_bp.get("/me")
@login_required
def get_me():
    return jsonify(public_user(g.user)), 200


@auth_bp.put("/me")
@login_required
def update_me():
    body = request.get_json(silent=True) or {}
    name = clean(body.get("name"), 60)
    phone = clean(body.get("phone"), 10)
    department = clean(body.get("department"), 60)
    register_number = clean(body.get("registerNumber"), 30).upper()
    year = clean(body.get("year"), 20)

    if not name or not phone or not department:
        return jsonify({"message": "Name, phone, and department are required"}), 400
    if not re.match(r"^\d{10}$", phone):
        return jsonify({"message": "Phone number must be 10 digits"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        if g.user["role"] == "STUDENT":
            if not register_number:
                cursor.close()
                return jsonify({"message": "Register number is required"}), 400
            cursor.execute(
                """
                UPDATE users
                SET name = %s, phone = %s, department = %s, register_number = %s, year = %s
                WHERE id = %s
                """,
                (name, phone, department, register_number, year or g.user["year"], g.user["id"]),
            )
        else:
            cursor.execute(
                "UPDATE users SET name = %s, phone = %s, department = %s WHERE id = %s",
                (name, phone, department, g.user["id"]),
            )
        conn.commit()
        cursor.execute("SELECT * FROM users WHERE id = %s", (g.user["id"],))
        updated = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()

    return jsonify(public_user(updated)), 200


@auth_bp.put("/me/password")
@login_required
def change_password():
    body = request.get_json(silent=True) or {}
    old_pw = str(body.get("oldPassword") or "")
    new_pw = str(body.get("newPassword") or "")

    if not old_pw or not new_pw:
        return jsonify({"message": "Current and new password are required"}), 400
    if len(new_pw) < 6:
        return jsonify({"message": "New password must be at least 6 characters"}), 400
    if not check_password_hash(g.user["password_hash"], old_pw):
        return jsonify({"message": "Current password is incorrect"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s",
            (generate_password_hash(new_pw), g.user["id"]),
        )
        conn.commit()
        cursor.close()
    finally:
        conn.close()

    return jsonify({"ok": True}), 200


@auth_bp.post("/admins")
@admin_required
def create_admin():
    body = request.get_json(silent=True) or {}
    name = clean(body.get("name"), 60)
    email = clean(body.get("email"), 100).lower()
    password = str(body.get("password") or "")
    department = clean(body.get("department"), 60) or "Administration"
    phone = clean(body.get("phone"), 10)

    if not name or not email or not password:
        return jsonify({"message": "Name, email, and password are required"}), 400
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"message": "Invalid email address"}), 400
    if len(password) < 6:
        return jsonify({"message": "Password must be at least 6 characters"}), 400
    if phone and not re.match(r"^\d{10}$", phone):
        return jsonify({"message": "Phone number must be 10 digits"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            cursor.close()
            return jsonify({"message": "Email is already registered"}), 409

        cursor.execute("SELECT id FROM users WHERE id LIKE 'A%' ORDER BY id DESC LIMIT 1")
        last = cursor.fetchone()
        next_num = int(last["id"][1:]) + 1 if last and last["id"][1:].isdigit() else 1
        new_id = f"A{next_num:03d}"

        cursor.execute(
            """
            INSERT INTO users (id, name, email, password_hash, role, department, register_number, phone, year)
            VALUES (%s, %s, %s, %s, 'ADMIN', %s, '', %s, '')
            """,
            (new_id, name, email, generate_password_hash(password), department, phone),
        )
        conn.commit()
        cursor.execute("SELECT * FROM users WHERE id = %s", (new_id,))
        created = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()

    return jsonify(public_user(created)), 201
