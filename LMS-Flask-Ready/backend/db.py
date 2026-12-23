import os
import sqlite3
from werkzeug.security import generate_password_hash

try:
    import config
except Exception:
    config = None

BASE_TMP = "/tmp" if os.environ.get("VERCEL") else os.path.expanduser("~")
DATA_DIR = os.path.join(BASE_TMP, ".lms_flask_data")
os.makedirs(DATA_DIR, exist_ok=True)
DEFAULT_SQLITE = os.path.join(DATA_DIR, "lms.db")

def is_sqlite() -> bool:
    db_type = os.environ.get("DB_TYPE") or (getattr(config, "DB_TYPE", "sqlite") if config else "sqlite")
    return str(db_type).lower() != "mysql"


class SQLiteCursorWrapper:
    def __init__(self, cur, dictionary=False):
        self._cur = cur
        self._dict = dictionary
        self.lastrowid = None

    def execute(self, sql, params=None):
        q = sql.replace("%s", "?")
        if params is not None:
            self._cur.execute(q, params)
        else:
            self._cur.execute(q)
        self.lastrowid = self._cur.lastrowid
        return self

    def fetchone(self):
        row = self._cur.fetchone()
        if row is None:
            return None
        if self._dict:
            cols = [d[0] for d in self._cur.description]
            return dict(zip(cols, row))
        return row

    def fetchall(self):
        rows = self._cur.fetchall()
        if self._dict:
            cols = [d[0] for d in self._cur.description]
            return [dict(zip(cols, r)) for r in rows]
        return rows

    def close(self):
        self._cur.close()


class SQLiteConnWrapper:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self, dictionary=False):
        return SQLiteCursorWrapper(self._conn.cursor(), dictionary=dictionary)

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def get_db_connection():
    if is_sqlite():
        db_path = (
            os.environ.get("SQLITE_PATH")
            or (getattr(config, "SQLITE_PATH", None) if config else None)
            or DEFAULT_SQLITE
        )
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        conn = sqlite3.connect(db_path)
        return SQLiteConnWrapper(conn)

    import mysql.connector
    mysql_cfg = getattr(config, "MYSQL_CONFIG", {}) if config else {}
    return mysql.connector.connect(**mysql_cfg)


def init_db():
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        id_col = "INTEGER PRIMARY KEY AUTOINCREMENT" if is_sqlite() else "INT AUTO_INCREMENT PRIMARY KEY"

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id VARCHAR(20) PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(120) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(20) NOT NULL,
                department VARCHAR(100) DEFAULT '',
                register_number VARCHAR(50) DEFAULT '',
                phone VARCHAR(20) DEFAULT '',
                year VARCHAR(30) DEFAULT ''
            )
            """
        )

        cursor.execute(
            f"""
            CREATE TABLE IF NOT EXISTS letters (
                id {id_col},
                user_id VARCHAR(20) NOT NULL,
                letter_type VARCHAR(60) NOT NULL,
                receiver VARCHAR(100) NOT NULL,
                receiver_id VARCHAR(20) DEFAULT '',
                subject VARCHAR(200) NOT NULL,
                content TEXT NOT NULL,
                letter_date VARCHAR(20) NOT NULL,
                status VARCHAR(20) DEFAULT 'PENDING',
                admin_remark TEXT,
                approved_by VARCHAR(100) DEFAULT '',
                approved_at VARCHAR(40) DEFAULT '',
                attachment VARCHAR(255) DEFAULT '',
                verify_code VARCHAR(60) DEFAULT '',
                priority VARCHAR(20) DEFAULT 'NORMAL',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        for col_name, col_def in [
            ("verify_code", "VARCHAR(60) DEFAULT ''"),
            ("attachment", "VARCHAR(255) DEFAULT ''"),
            ("priority", "VARCHAR(20) DEFAULT 'NORMAL'"),
            ("approved_by", "VARCHAR(100) DEFAULT ''"),
            ("approved_at", "VARCHAR(40) DEFAULT ''"),
            ("receiver_id", "VARCHAR(20) DEFAULT ''"),
        ]:
            try:
                cursor.execute(f"ALTER TABLE letters ADD COLUMN {col_name} {col_def}")
            except Exception:
                pass

        cursor.execute("SELECT id FROM users WHERE email = %s", ("admin@lms.com",))
        if not cursor.fetchone():
            cursor.execute(
                """
                INSERT INTO users (id, name, email, password_hash, role, department, register_number, phone, year)
                VALUES (%s, %s, %s, %s, 'ADMIN', %s, '', %s, '')
                """,
                ("A001", "System Admin", "admin@lms.com", generate_password_hash("admin123"), "Administration", "9876543210"),
            )

        cursor.execute("SELECT id FROM users WHERE email = %s", ("student@lms.com",))
        if not cursor.fetchone():
            cursor.execute(
                """
                INSERT INTO users (id, name, email, password_hash, role, department, register_number, phone, year)
                VALUES (%s, %s, %s, %s, 'STUDENT', %s, %s, %s, %s)
                """,
                ("S001", "Arun Kumar", "student@lms.com", generate_password_hash("student123"), "Computer Science", "21CS001", "9876500001", "III Year"),
            )

        conn.commit()
        cursor.close()
    finally:
        conn.close()