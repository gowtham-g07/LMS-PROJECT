import os
import re
import socket
import uuid
from datetime import date, datetime
from flask import Blueprint, request, jsonify, g, send_from_directory
from werkzeug.utils import secure_filename
from db import get_db_connection, is_sqlite
from auth import login_required, admin_required
from qr_util import generate_qr_svg

letter_bp = Blueprint("letters", __name__)

UPLOAD_DIR = os.path.join(os.path.expanduser("~"), ".lms_flask_data", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
ALLOWED_EXT = {"pdf", "png", "jpg", "jpeg"}


def clean(val, max_len: int) -> str:
    return str("" if val is None else val).strip()[:max_len]


def get_admin_dept_filter():
    """Returns department name if admin is department-scoped, else None (super admin)."""
    dept = (g.user.get("department") or "").strip()
    if dept and dept.lower() not in ("administration", "all", "super admin"):
        return dept
    return None


def serialize_letter(row: dict) -> dict:
    letter_date = row["letter_date"]
    if hasattr(letter_date, "isoformat"):
        letter_date = letter_date.isoformat()
    created_at = row["created_at"]
    if hasattr(created_at, "isoformat"):
        created_at = created_at.isoformat()
    updated_at = row["updated_at"]
    if hasattr(updated_at, "isoformat"):
        updated_at = updated_at.isoformat()

    v_code = row.get("verify_code") or ""
    host = request.host_url.rstrip("/") if request else "http://localhost:5000"
    if "localhost" in host or "127.0.0.1" in host:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
            if lan_ip and not lan_ip.startswith("127."):
                host = f"http://{lan_ip}:5000"
        except Exception:
            pass
    qr_svg = generate_qr_svg(f"{host}/verify.html?code={v_code}") if v_code else ""

    return {
        "id": str(row["id"]),
        "userId": row["user_id"],
        "studentName": row.get("student_name", ""),
        "registerNumber": row.get("register_number", ""),
        "department": row.get("department", ""),
        "letterType": row["letter_type"],
        "receiver": row["receiver"],
        "receiverId": row.get("receiver_id") or "",
        "subject": row["subject"],
        "content": row["content"],
        "letterDate": str(letter_date),
        "priority": (row.get("priority") or "NORMAL").upper(),
        "status": row["status"],
        "adminRemark": row["admin_remark"] or "",
        "approvedBy": row.get("approved_by") or "",
        "approvedAt": row.get("approved_at") or "",
        "attachment": row.get("attachment") or "",
        "verifyCode": v_code,
        "qrSvg": qr_svg,
        "createdAt": str(created_at),
        "updatedAt": str(updated_at),
    }


def validate_letter_payload(body: dict):
    letter_type = clean(body.get("letterType"), 40)
    receiver = clean(body.get("receiver"), 60)
    receiver_id = clean(body.get("receiverId"), 20)
    subject = clean(body.get("subject"), 150)
    content = clean(body.get("content"), 3000)
    letter_date = clean(body.get("letterDate"), 10) or date.today().isoformat()
    attachment = clean(body.get("attachment"), 255)
    priority = clean(body.get("priority"), 10).upper()
    if priority not in ("NORMAL", "URGENT"):
        priority = "NORMAL"

    if not letter_type or not receiver or not subject or not content:
        return None, "All fields are required"
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", letter_date):
        return None, "Invalid date"

    return {
        "letter_type": letter_type,
        "receiver": receiver,
        "receiver_id": receiver_id,
        "subject": subject,
        "content": content,
        "letter_date": letter_date,
        "attachment": attachment,
        "priority": priority,
    }, None


def fetch_letter_by_id(cursor, letter_id: int):
    cursor.execute(
        """
        SELECT l.*, u.name AS student_name, u.register_number, u.department
        FROM letters l
        JOIN users u ON l.user_id = u.id
        WHERE l.id = %s
        """,
        (letter_id,),
    )
    return cursor.fetchone()


def admin_can_access_letter(letter: dict) -> bool:
    """Only the assigned receiver admin (or matching dept for old letters) can access."""
    r_id = (letter.get("receiver_id") or "").strip()
    if r_id:
        return r_id == g.user["id"]
    dept = get_admin_dept_filter()
    if dept:
        return letter.get("department") == dept
    return True


@letter_bp.get("/admins")
@login_required
def list_admins():
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, name, department FROM users WHERE role = 'ADMIN' ORDER BY name ASC"
        )
        rows = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()
    return jsonify(rows), 200


@letter_bp.get("/dashboard")
@login_required
def dashboard():
    is_admin = g.user["role"] == "ADMIN"
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        if is_admin:
            dept = get_admin_dept_filter()
            if dept:
                cursor.execute(
                    """
                    SELECT
                        COUNT(*) AS totalLetters,
                        COALESCE(SUM(CASE WHEN l.status = 'PENDING' THEN 1 ELSE 0 END), 0) AS pendingLetters,
                        COALESCE(SUM(CASE WHEN l.status = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approvedLetters,
                        COALESCE(SUM(CASE WHEN l.status = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejectedLetters
                    FROM letters l
                    JOIN users u ON l.user_id = u.id
                    WHERE (l.receiver_id = %s OR (COALESCE(l.receiver_id, '') = '' AND u.department = %s))
                    """,
                    (g.user["id"], dept),
                )
            else:
                cursor.execute(
                    """
                    SELECT
                        COUNT(*) AS totalLetters,
                        COALESCE(SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END), 0) AS pendingLetters,
                        COALESCE(SUM(CASE WHEN status = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approvedLetters,
                        COALESCE(SUM(CASE WHEN status = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejectedLetters
                    FROM letters
                    WHERE (receiver_id = %s OR COALESCE(receiver_id, '') = '')
                    """,
                    (g.user["id"],),
                )
        else:
            cursor.execute(
                """
                SELECT
                    COUNT(*) AS totalLetters,
                    COALESCE(SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END), 0) AS pendingLetters,
                    COALESCE(SUM(CASE WHEN status = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approvedLetters,
                    COALESCE(SUM(CASE WHEN status = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejectedLetters
                FROM letters
                WHERE user_id = %s
                """,
                (g.user["id"],),
            )
        row = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()

    return jsonify(
        {
            "totalLetters": int(row["totalLetters"] or 0),
            "pendingLetters": int(row["pendingLetters"] or 0),
            "approvedLetters": int(row["approvedLetters"] or 0),
            "rejectedLetters": int(row["rejectedLetters"] or 0),
        }
    ), 200


@letter_bp.get("/letters")
@login_required
def list_letters():
    is_admin = g.user["role"] == "ADMIN"
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        if is_admin:
            dept = get_admin_dept_filter()
            if dept:
                cursor.execute(
                    """
                    SELECT l.*, u.name AS student_name, u.register_number, u.department
                    FROM letters l
                    JOIN users u ON l.user_id = u.id
                    WHERE (l.receiver_id = %s OR (COALESCE(l.receiver_id, '') = '' AND u.department = %s))
                    ORDER BY
                        CASE WHEN l.status = 'PENDING' AND l.priority = 'URGENT' THEN 0 ELSE 1 END,
                        l.id DESC
                    """,
                    (g.user["id"], dept),
                )
            else:
                cursor.execute(
                    """
                    SELECT l.*, u.name AS student_name, u.register_number, u.department
                    FROM letters l
                    JOIN users u ON l.user_id = u.id
                    WHERE (l.receiver_id = %s OR COALESCE(l.receiver_id, '') = '')
                    ORDER BY
                        CASE WHEN l.status = 'PENDING' AND l.priority = 'URGENT' THEN 0 ELSE 1 END,
                        l.id DESC
                    """,
                    (g.user["id"],),
                )
        else:
            cursor.execute(
                """
                SELECT l.*, u.name AS student_name, u.register_number, u.department
                FROM letters l
                JOIN users u ON l.user_id = u.id
                WHERE l.user_id = %s
                ORDER BY l.id DESC
                """,
                (g.user["id"],),
            )
        rows = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()

    return jsonify([serialize_letter(r) for r in rows]), 200


@letter_bp.post("/letters")
@login_required
def create_letter():
    if g.user["role"] == "ADMIN":
        return jsonify({"message": "Only students can create letters"}), 403

    body = request.get_json(silent=True) or {}
    data, error = validate_letter_payload(body)
    if error:
        return jsonify({"message": error}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            INSERT INTO letters (user_id, letter_type, receiver, receiver_id, subject, content, letter_date, status, admin_remark, approved_by, approved_at, attachment, verify_code, priority)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'PENDING', '', '', '', %s, '', %s)
            """,
            (
                g.user["id"],
                data["letter_type"],
                data["receiver"],
                data["receiver_id"],
                data["subject"],
                data["content"],
                data["letter_date"],
                data["attachment"],
                data["priority"],
            ),
        )
        new_id = cursor.lastrowid
        conn.commit()
        created = fetch_letter_by_id(cursor, new_id)
        cursor.close()
    finally:
        conn.close()

    return jsonify(serialize_letter(created)), 201


@letter_bp.get("/letters/<int:letter_id>")
@login_required
def get_letter(letter_id: int):
    is_admin = g.user["role"] == "ADMIN"
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        letter = fetch_letter_by_id(cursor, letter_id)
        cursor.close()
    finally:
        conn.close()

    if not letter or (not is_admin and letter["user_id"] != g.user["id"]):
        return jsonify({"message": "Letter not found"}), 404

    if is_admin and not admin_can_access_letter(letter):
        return jsonify({"message": "Letter not found"}), 404

    return jsonify(serialize_letter(letter)), 200


@letter_bp.put("/letters/<int:letter_id>")
@login_required
def update_letter(letter_id: int):
    if g.user["role"] == "ADMIN":
        return jsonify({"message": "Only pending letters can be edited"}), 400

    body = request.get_json(silent=True) or {}
    data, error = validate_letter_payload(body)
    if error:
        return jsonify({"message": error}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        letter = fetch_letter_by_id(cursor, letter_id)
        if not letter or letter["user_id"] != g.user["id"]:
            cursor.close()
            return jsonify({"message": "Letter not found"}), 404
        if letter["status"] != "PENDING":
            cursor.close()
            return jsonify({"message": "Only pending letters can be edited"}), 400

        attachment = data["attachment"] if data["attachment"] else (letter.get("attachment") or "")
        cursor.execute(
            """
            UPDATE letters
            SET letter_type = %s, receiver = %s, receiver_id = %s, subject = %s, content = %s, letter_date = %s, attachment = %s, priority = %s, updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (
                data["letter_type"],
                data["receiver"],
                data["receiver_id"],
                data["subject"],
                data["content"],
                data["letter_date"],
                attachment,
                data["priority"],
                letter_id,
            ),
        )
        conn.commit()
        updated = fetch_letter_by_id(cursor, letter_id)
        cursor.close()
    finally:
        conn.close()

    return jsonify(serialize_letter(updated)), 200


@letter_bp.delete("/letters/<int:letter_id>")
@login_required
def delete_letter(letter_id: int):
    if g.user["role"] == "ADMIN":
        return jsonify({"message": "Only pending letters can be deleted"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        letter = fetch_letter_by_id(cursor, letter_id)
        if not letter or letter["user_id"] != g.user["id"]:
            cursor.close()
            return jsonify({"message": "Letter not found"}), 404
        if letter["status"] != "PENDING":
            cursor.close()
            return jsonify({"message": "Only pending letters can be deleted"}), 400

        cursor.execute("DELETE FROM letters WHERE id = %s", (letter_id,))
        conn.commit()
        cursor.close()
    finally:
        conn.close()

    return jsonify({"ok": True}), 200


@letter_bp.put("/letters/<int:letter_id>/status")
@admin_required
def update_letter_status(letter_id: int):
    body = request.get_json(silent=True) or {}
    status = clean(body.get("status"), 20).upper()
    remark = clean(body.get("remark"), 300)

    if status not in ("APPROVED", "REJECTED"):
        return jsonify({"message": "Status must be APPROVED or REJECTED"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        letter = fetch_letter_by_id(cursor, letter_id)
        if not letter:
            cursor.close()
            return jsonify({"message": "Letter not found"}), 404

        if not admin_can_access_letter(letter):
            cursor.close()
            return jsonify({"message": "Not authorized for this letter"}), 403

        if letter["status"] != "PENDING":
            cursor.close()
            return jsonify({"message": "This letter was already processed"}), 400

        v_code = f"LMS-{date.today().year}-{letter_id:04d}-{uuid.uuid4().hex[:6].upper()}" if status == "APPROVED" else ""
        approver_name = g.user.get("name") or g.user.get("email") or "Admin"
        approved_at = datetime.now().strftime("%Y-%m-%d %I:%M %p") if status == "APPROVED" else ""

        cursor.execute(
            "UPDATE letters SET status = %s, admin_remark = %s, approved_by = %s, approved_at = %s, verify_code = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
            (status, remark, approver_name, approved_at, v_code, letter_id),
        )
        conn.commit()
        updated = fetch_letter_by_id(cursor, letter_id)
        cursor.close()
    finally:
        conn.close()

    return jsonify(serialize_letter(updated)), 200


@letter_bp.get("/students")
@admin_required
def list_students():
    dept = get_admin_dept_filter()
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        if dept:
            cursor.execute(
                """
                SELECT u.id, u.name, u.email, u.department, u.register_number, u.phone, u.year,
                       COUNT(l.id) AS total_letters
                FROM users u
                LEFT JOIN letters l ON l.user_id = u.id
                WHERE u.role = 'STUDENT' AND u.department = %s
                GROUP BY u.id, u.name, u.email, u.department, u.register_number, u.phone, u.year
                ORDER BY u.id ASC
                """,
                (dept,),
            )
        else:
            cursor.execute(
                """
                SELECT u.id, u.name, u.email, u.department, u.register_number, u.phone, u.year,
                       COUNT(l.id) AS total_letters
                FROM users u
                LEFT JOIN letters l ON l.user_id = u.id
                WHERE u.role = 'STUDENT'
                GROUP BY u.id, u.name, u.email, u.department, u.register_number, u.phone, u.year
                ORDER BY u.id ASC
                """
            )
        rows = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()

    return jsonify(
        [
            {
                "id": r["id"],
                "name": r["name"],
                "email": r["email"],
                "department": r["department"] or "-",
                "registerNumber": r["register_number"] or "-",
                "phone": r["phone"] or "-",
                "year": r["year"] or "-",
                "totalLetters": int(r["total_letters"] or 0),
            }
            for r in rows
        ]
    ), 200


@letter_bp.post("/upload")
@login_required
def upload_proof():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"message": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED_EXT:
        return jsonify({"message": "Allowed formats: PDF, PNG, JPG"}), 400
    safe_name = f"{uuid.uuid4().hex[:10]}_{secure_filename(f.filename)}"
    f.save(os.path.join(UPLOAD_DIR, safe_name))
    return jsonify({"filename": safe_name}), 201


@letter_bp.get("/uploads/<path:filename>")
def serve_upload(filename: str):
    return send_from_directory(UPLOAD_DIR, filename)


@letter_bp.get("/verify/<code>")
def verify_letter(code: str):
    clean_code = clean(code, 40)
    if not clean_code:
        return jsonify({"valid": False, "message": "Invalid verification code"}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT l.*, u.name AS student_name, u.register_number, u.department
            FROM letters l
            JOIN users u ON l.user_id = u.id
            WHERE l.verify_code = %s AND l.status = 'APPROVED'
            """,
            (clean_code,),
        )
        row = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()

    if not row:
        return jsonify({"valid": False, "message": "Certificate not found or not approved"}), 404
    return jsonify({"valid": True, "letter": serialize_letter(row)}), 200


@letter_bp.get("/notifications")
@login_required
def notifications():
    is_admin = g.user["role"] == "ADMIN"
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        if is_admin:
            dept = get_admin_dept_filter()
            if dept:
                cursor.execute(
                    """
                    SELECT l.id, l.letter_type, l.subject, l.status, l.priority, u.name AS student_name
                    FROM letters l
                    JOIN users u ON l.user_id = u.id
                    WHERE l.status = 'PENDING'
                      AND (l.receiver_id = %s OR (COALESCE(l.receiver_id, '') = '' AND u.department = %s))
                    ORDER BY CASE WHEN l.priority = 'URGENT' THEN 0 ELSE 1 END, l.id DESC
                    LIMIT 8
                    """,
                    (g.user["id"], dept),
                )
            else:
                cursor.execute(
                    """
                    SELECT l.id, l.letter_type, l.subject, l.status, l.priority, u.name AS student_name
                    FROM letters l
                    JOIN users u ON l.user_id = u.id
                    WHERE l.status = 'PENDING'
                      AND (l.receiver_id = %s OR COALESCE(l.receiver_id, '') = '')
                    ORDER BY CASE WHEN l.priority = 'URGENT' THEN 0 ELSE 1 END, l.id DESC
                    LIMIT 8
                    """,
                    (g.user["id"],),
                )
        else:
            cursor.execute(
                """
                SELECT id, letter_type, subject, status, admin_remark
                FROM letters
                WHERE user_id = %s AND status != 'PENDING'
                ORDER BY updated_at DESC
                LIMIT 8
                """,
                (g.user["id"],),
            )
        rows = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()

    items = [
        {
            "id": str(r["id"]),
            "text": (
                f"{'[URGENT] ' if r.get('priority') == 'URGENT' else ''}#{r['id']} {r['student_name']} - {r['letter_type']} (Pending)"
                if is_admin
                else f"#{r['id']} {r['letter_type']} was {r['status'].title()}"
            ),
            "link": f"{'letter-details' if is_admin else 'user-letter-details'}.html?id={r['id']}",
        }
        for r in rows
    ]
    return jsonify({"count": len(items), "items": items}), 200


@letter_bp.get("/reports")
@admin_required
def reports():
    start_date = clean(request.args.get("from"), 10)
    end_date = clean(request.args.get("to"), 10)
    dept = get_admin_dept_filter()

    where_clauses = []
    params = []
    if start_date and re.match(r"^\d{4}-\d{2}-\d{2}$", start_date):
        where_clauses.append("l.letter_date >= %s")
        params.append(start_date)
    if end_date and re.match(r"^\d{4}-\d{2}-\d{2}$", end_date):
        where_clauses.append("l.letter_date <= %s")
        params.append(end_date)
    if dept:
        where_clauses.append("(l.receiver_id = %s OR (COALESCE(l.receiver_id, '') = '' AND u.department = %s))")
        params.extend([g.user["id"], dept])
    else:
        where_clauses.append("(l.receiver_id = %s OR COALESCE(l.receiver_id, '') = '')")
        params.append(g.user["id"])

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    month_expr = "SUBSTR(l.letter_date, 1, 7)" if is_sqlite() else "DATE_FORMAT(l.letter_date, '%Y-%m')"

    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            f"""
            SELECT
                COUNT(*) AS totalLetters,
                COALESCE(SUM(CASE WHEN l.status = 'PENDING' THEN 1 ELSE 0 END), 0) AS pendingLetters,
                COALESCE(SUM(CASE WHEN l.status = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approvedLetters,
                COALESCE(SUM(CASE WHEN l.status = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejectedLetters
            FROM letters l
            JOIN users u ON l.user_id = u.id
            {where_sql}
            """,
            tuple(params),
        )
        totals = cursor.fetchone()

        cursor.execute(
            f"""
            SELECT
                {month_expr} AS month,
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN l.status = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approved,
                COALESCE(SUM(CASE WHEN l.status = 'PENDING' THEN 1 ELSE 0 END), 0) AS pending,
                COALESCE(SUM(CASE WHEN l.status = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejected
            FROM letters l
            JOIN users u ON l.user_id = u.id
            {where_sql}
            GROUP BY {month_expr}
            ORDER BY month ASC
            """,
            tuple(params),
        )
        monthly_rows = cursor.fetchall()

        cursor.execute(
            f"""
            SELECT
                l.letter_type AS letterType,
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN l.status = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approved,
                COALESCE(SUM(CASE WHEN l.status = 'PENDING' THEN 1 ELSE 0 END), 0) AS pending,
                COALESCE(SUM(CASE WHEN l.status = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejected
            FROM letters l
            JOIN users u ON l.user_id = u.id
            {where_sql}
            GROUP BY l.letter_type
            ORDER BY total DESC
            """,
            tuple(params),
        )
        type_rows = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()

    return jsonify(
        {
            "totalLetters": int(totals["totalLetters"] or 0),
            "pendingLetters": int(totals["pendingLetters"] or 0),
            "approvedLetters": int(totals["approvedLetters"] or 0),
            "rejectedLetters": int(totals["rejectedLetters"] or 0),
            "monthly": [
                {
                    "month": r["month"],
                    "total": int(r["total"]),
                    "approved": int(r["approved"]),
                    "pending": int(r["pending"]),
                    "rejected": int(r["rejected"]),
                }
                for r in monthly_rows
            ],
            "byType": [
                {
                    "letterType": r["letterType"],
                    "total": int(r["total"]),
                    "approved": int(r["approved"]),
                    "pending": int(r["pending"]),
                    "rejected": int(r["rejected"]),
                }
                for r in type_rows
            ],
        }
    ), 200