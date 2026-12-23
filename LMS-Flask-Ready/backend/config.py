import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "lms-dev-secret-key-change-me")
    PORT = int(os.getenv("PORT", 5000))
    DEBUG = False

    # Database engine: "sqlite" (works out-of-the-box, no MySQL service needed) or "mysql"
    DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").strip().lower()
    SQLITE_PATH = os.getenv("SQLITE_PATH", os.path.join(os.path.expanduser("~"), "lms.db"))

    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", 3306))
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "lms_db")

    TOKEN_MAX_AGE = int(os.getenv("TOKEN_MAX_AGE", 86400 * 7))  # 7 days
