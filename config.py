import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "pbvm-pandurtitha-sports-2027-secret-key")
    _raw_db_url = os.environ.get("DATABASE_URL", "").strip()
    if _raw_db_url.startswith("postgres://"):
        _raw_db_url = _raw_db_url.replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_DATABASE_URI = _raw_db_url or f"sqlite:///{BASE_DIR / 'instance' / 'events.db'}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }

    COLLEGE_NAME = "Padmashri Babasaheb Vengurlekar Mahavidyalaya, Pandurtitha"
    COLLEGE_SHORT = "PBVM Pandurtitha"
    EVENT_SEASON = 'IT Tech Event 2027 "TECHREX"'

    UPI_ID = os.environ.get("UPI_ID", "pbvm.techrex@upi")
    UPI_PAYEE_NAME = os.environ.get("UPI_PAYEE_NAME", "PBVM TECHREX 2027")

    DEFAULT_ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    DEFAULT_ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
