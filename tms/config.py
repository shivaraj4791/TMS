"""Application configuration. Secrets never live in this file."""

import os
import secrets
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent
MIGRATIONS_DIR = PROJECT_DIR / "migrations"


def instance_path() -> Path:
    """Folder for the database, secret key, uploads and backups (git-ignored)."""
    return Path(os.environ.get("TMS_INSTANCE_PATH", PROJECT_DIR / "instance")).resolve()


def load_or_create_secret_key(folder: Path) -> str:
    """Generate a random secret key on first run and keep it in the instance folder."""
    folder.mkdir(parents=True, exist_ok=True)
    key_file = folder / "secret_key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32), encoding="utf-8")
        try:
            key_file.chmod(0o600)
        except OSError:  # Windows: permissions are managed differently
            pass
    return key_file.read_text(encoding="utf-8").strip()


class Config:
    TESTING = False
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Local HTTP by default; set TMS_SECURE_COOKIES=1 when served over HTTPS.
    SESSION_COOKIE_SECURE = os.environ.get("TMS_SECURE_COOKIES") == "1"
    REMEMBER_COOKIE_DURATION = 0
    WTF_CSRF_TIME_LIMIT = None  # token valid for the session; session itself times out
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # hard ceiling; per-upload limit comes from settings
    BABEL_DEFAULT_LOCALE = "en"
    BABEL_DEFAULT_TIMEZONE = "Asia/Kolkata"
    SHOP_TIMEZONE = "Asia/Kolkata"


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
