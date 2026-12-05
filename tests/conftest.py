import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["SUPPORT_AGENT_ENGINE"] = "offline"
os.environ["DEMO_TODAY"] = "2026-12-04"
for key in ("SHOPIFY_STORE_DOMAIN", "SLACK_WEBHOOK_URL", "SHEETS_WEBHOOK_URL", "SMTP_HOST", "IMAP_HOST", "XAI_API_KEY"):
    os.environ.pop(key, None)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    from support_agent.config import Settings

    return Settings()


@pytest.fixture
def store():
    from support_agent.store import DemoStore

    return DemoStore()
