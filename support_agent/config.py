"""Settings, read from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SKILL_PATH = ROOT / ".claude" / "skills" / "support-reply" / "SKILL.md"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader so the project has no python-dotenv dependency."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    # Claude
    model: str = field(default_factory=lambda: _env("SUPPORT_AGENT_MODEL", "claude-opus-5-5"))
    effort: str = field(default_factory=lambda: _env("SUPPORT_AGENT_EFFORT", "medium"))
    # "claude" uses the Claude API; "offline" uses a rule-based stand-in (tests / no API key).
    engine: str = field(default_factory=lambda: _env("SUPPORT_AGENT_ENGINE", "claude"))

    # Business rules
    auto_refund_limit: float = field(default_factory=lambda: float(_env("AUTO_REFUND_LIMIT_USD", "75")))
    return_window_days: int = field(default_factory=lambda: int(_env("RETURN_WINDOW_DAYS", "30")))
    min_confidence: float = field(default_factory=lambda: float(_env("MIN_CONFIDENCE", "0.7")))
    # Fixed "today" keeps the demo data consistent. Set DEMO_TODAY= (empty) for the real date.
    demo_today: str = field(default_factory=lambda: _env("DEMO_TODAY", "2026-12-04"))

    # Paths
    state_dir: Path = field(default_factory=lambda: Path(_env("STATE_DIR", str(ROOT / "state"))))

    # Shopify (live mode when both are set)
    shopify_domain: str = field(default_factory=lambda: _env("SHOPIFY_STORE_DOMAIN"))
    shopify_token: str = field(default_factory=lambda: _env("SHOPIFY_ADMIN_TOKEN"))
    shopify_api_version: str = field(default_factory=lambda: _env("SHOPIFY_API_VERSION", "2025-10"))

    # Email (live mode when set)
    imap_host: str = field(default_factory=lambda: _env("IMAP_HOST"))
    smtp_host: str = field(default_factory=lambda: _env("SMTP_HOST"))
    smtp_port: int = field(default_factory=lambda: int(_env("SMTP_PORT", "587")))
    mail_user: str = field(default_factory=lambda: _env("MAIL_USER"))
    mail_password: str = field(default_factory=lambda: _env("MAIL_PASSWORD"))

    # Slack and Google Sheets (live mode when set)
    slack_webhook_url: str = field(default_factory=lambda: _env("SLACK_WEBHOOK_URL"))
    sheets_webhook_url: str = field(default_factory=lambda: _env("SHEETS_WEBHOOK_URL"))
    console_url: str = field(default_factory=lambda: _env("CONSOLE_URL", "http://127.0.0.1:8000"))

    # Grok (xAI) for the marketing digest; falls back to Claude when unset
    xai_api_key: str = field(default_factory=lambda: _env("XAI_API_KEY"))
    xai_model: str = field(default_factory=lambda: _env("XAI_MODEL"))

    def today(self) -> date:
        return date.fromisoformat(self.demo_today) if self.demo_today else date.today()

    @property
    def shopify_live(self) -> bool:
        return bool(self.shopify_domain and self.shopify_token)


def get_settings() -> Settings:
    return Settings()
