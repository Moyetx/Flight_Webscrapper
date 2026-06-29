"""Central configuration loaded from environment variables / .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class EmailConfig:
    host: str
    port: int
    user: str
    password: str
    sender: str
    use_ssl: bool

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.user and self.password)


@dataclass(frozen=True)
class Config:
    telegram_token: str
    email: EmailConfig
    scraper_fetch_mode: str
    database_path: str
    watch_interval_minutes: int


def load_config() -> Config:
    """Build a Config object from the current environment."""
    email = EmailConfig(
        host=os.getenv("SMTP_HOST", ""),
        port=int(os.getenv("SMTP_PORT", "587")),
        user=os.getenv("SMTP_USER", ""),
        password=os.getenv("SMTP_PASSWORD", ""),
        sender=os.getenv("SMTP_FROM", os.getenv("SMTP_USER", "")),
        use_ssl=_bool(os.getenv("SMTP_USE_SSL"), default=False),
    )
    return Config(
        telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        email=email,
        scraper_fetch_mode=os.getenv("SCRAPER_FETCH_MODE", "fallback"),
        database_path=os.getenv("DATABASE_PATH", "flight_bot.db"),
        watch_interval_minutes=int(os.getenv("WATCH_INTERVAL_MINUTES", "360")),
    )
