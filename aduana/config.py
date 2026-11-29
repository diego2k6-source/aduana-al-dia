"""Settings: config/settings.json plus environment variables (secrets never live in the repo)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "settings.json"
DATA_DIR = ROOT / "data"
SITE_DIR = ROOT / "site"

PUBLISH_MODES = ("review", "hold-failures", "auto")


def env(name: str, default: str = "") -> str:
    value = os.environ.get(name, "")
    return value.strip() if value.strip() else default


def env_flag(name: str) -> bool:
    return env(name).lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    raw: dict
    site_url: str
    publish_mode: str
    dry_run: bool
    data_dir: Path = DATA_DIR
    site_dir: Path = SITE_DIR
    secrets: dict = field(default_factory=dict)

    @property
    def brand(self) -> dict:
        return self.raw["brand"]

    def source(self, name: str) -> dict:
        return self.raw["sources"].get(name, {})

    def get(self, key: str, default=None):
        return self.raw.get(key, default)


SECRET_NAMES = [
    # LLM translation providers (all optional; tried in this order)
    "GROQ_API_KEY", "GROQ_MODEL",
    "GEMINI_API_KEY", "GEMINI_MODEL",
    "OPENROUTER_API_KEY", "OPENROUTER_MODEL",
    "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_AI_TOKEN",
    # Social
    "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHANNEL_ID", "OWNER_TELEGRAM_CHAT_ID",
    "FB_PAGE_ID", "FB_PAGE_TOKEN", "IG_USER_ID", "GRAPH_API_VERSION",
    "THREADS_USER_ID", "THREADS_TOKEN",
    "BSKY_HANDLE", "BSKY_APP_PASSWORD",
    # Email digest
    "WORKER_URL", "INTERNAL_API_TOKEN", "BREVO_API_KEY", "DIGEST_REPLY_TO",
    "DIGEST_FROM_EMAIL", "DIGEST_FROM_NAME", "BUSINESS_POSTAL_ADDRESS",
    # Site / payments
    "PAYMENT_LINK_URL", "CUSTOMER_PORTAL_URL", "CONTACT_EMAIL",
    # GitHub context (set automatically inside Actions)
    "GITHUB_REPOSITORY", "GITHUB_SERVER_URL", "GITHUB_RUN_ID",
]


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Local convenience: read KEY=VALUE lines without overriding the real environment."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_settings(config_path: Path | None = None) -> Settings:
    load_dotenv()
    path = config_path or CONFIG_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))
    site_url = env("SITE_URL", raw.get("site_url", "")).rstrip("/")
    mode = env("PUBLISH_MODE", raw.get("publish_mode", "hold-failures"))
    if mode not in PUBLISH_MODES:
        raise ValueError(f"PUBLISH_MODE must be one of {PUBLISH_MODES}, got {mode!r}")
    secrets = {name: env(name) for name in SECRET_NAMES}
    data_dir = Path(env("ADUANA_DATA_DIR", str(DATA_DIR)))
    site_dir = Path(env("ADUANA_SITE_DIR", str(SITE_DIR)))
    return Settings(
        raw=raw,
        site_url=site_url,
        publish_mode=mode,
        dry_run=env_flag("DRY_RUN"),
        data_dir=data_dir,
        site_dir=site_dir,
        secrets=secrets,
    )
