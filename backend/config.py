"""Runtime configuration and production safety checks.

APP_ENV=production turns on strict checks: the process refuses to start without a
strong APP_SECRET and with wildcard CORS. Development keeps a fixed fallback secret so
local demos stay reproducible across restarts, and logs a warning about it.
"""
import logging
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv

ENV_PATH = Path(__file__).parent.parent / ".env"
load_dotenv(ENV_PATH)

log = logging.getLogger("boliledger")

DEV_FALLBACK_SECRET = "boliledger-dev-secret-change-me"
KNOWN_PLACEHOLDER_SECRETS = {
    DEV_FALLBACK_SECRET,
    "change-this-to-a-long-random-string",
    "changeme",
    "secret",
}
MIN_SECRET_LENGTH = 32


def app_env() -> str:
    return os.getenv("APP_ENV", "development").strip().lower() or "development"


def is_production() -> bool:
    return app_env() == "production"


def app_secret() -> bytes:
    secret = os.getenv("APP_SECRET", "").strip()
    if not secret:
        if is_production():
            # validate_config() stops startup before this can be reached in production.
            raise RuntimeError("APP_SECRET is required when APP_ENV=production")
        return DEV_FALLBACK_SECRET.encode("utf-8")
    return secret.encode("utf-8")


def cors_origins() -> List[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    return [o.strip() for o in raw.split(",") if o.strip()]


def max_audio_bytes() -> int:
    try:
        return int(os.getenv("MAX_AUDIO_BYTES", str(10 * 1024 * 1024)))
    except ValueError:
        return 10 * 1024 * 1024


def config_errors() -> List[str]:
    """Return the reasons the current configuration is unsafe for production (empty = OK)."""
    errors: List[str] = []
    if not is_production():
        return errors
    secret = os.getenv("APP_SECRET", "").strip()
    if not secret:
        errors.append("APP_SECRET is not set.")
    elif secret in KNOWN_PLACEHOLDER_SECRETS:
        errors.append("APP_SECRET is a known placeholder value.")
    elif len(secret) < MIN_SECRET_LENGTH:
        errors.append(f"APP_SECRET must be at least {MIN_SECRET_LENGTH} characters.")
    if "*" in cors_origins():
        errors.append("CORS_ORIGINS must list explicit origins in production, not '*'.")
    return errors


def validate_config() -> None:
    errors = config_errors()
    if errors:
        raise RuntimeError("Refusing to start with an unsafe production configuration: " + " ".join(errors))
    if not is_production():
        if not os.getenv("APP_SECRET", "").strip():
            log.warning("APP_SECRET not set; using the development fallback secret (APP_ENV=%s).", app_env())
    elif not os.getenv("DATABASE_URL", "").strip():
        log.warning("APP_ENV=production with SQLite storage. Make sure SQLITE_PATH is on a persistent volume.")
