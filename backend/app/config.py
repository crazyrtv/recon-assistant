"""All runtime settings in one place, read from environment variables.

Nothing else in the code reads os.environ, so hosting (Docker, Azure App Service, AWS) only
needs these variables set.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _bool(v: str | None, default: bool) -> bool:
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    # sqlite:///path/to/folder (one .db file per workspace)  or  postgresql://user:pass@host/db (one schema per workspace)
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL")
                              or f"sqlite:///{os.environ.get('RECON_WORKSPACES', ROOT / 'data' / 'workspaces')}")
    inbox_root: Path = field(default_factory=lambda: Path(os.environ.get("RECON_INBOX", ROOT / "data" / "inbox")))
    timezone: str = field(default_factory=lambda: os.environ.get("RECON_TZ", "America/Toronto"))
    scheduler_enabled: bool = field(default_factory=lambda: _bool(os.environ.get("RECON_SCHEDULER"), True))
    log_level: str = field(default_factory=lambda: os.environ.get("RECON_LOG_LEVEL", "INFO").upper())
    log_json: bool = field(default_factory=lambda: _bool(os.environ.get("RECON_LOG_JSON"), False))
    log_file: str | None = field(default_factory=lambda: os.environ.get("RECON_LOG_FILE", str(ROOT / "data" / "logs" / "recon.log")) or None)
    team_mode: bool = field(default_factory=lambda: _bool(os.environ.get("RECON_TEAM_MODE"), False))  # off: one person does everything
    user_name: str = field(default_factory=lambda: os.environ.get("RECON_USER_NAME", "Finance Manager"))   # the single user's name in the audit trail
    host: str = field(default_factory=lambda: os.environ.get("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("PORT", "8000")))

    def safe(self) -> dict:
        url = self.database_url
        if "@" in url:  # hide credentials
            url = url.split("://", 1)[0] + "://***@" + url.split("@", 1)[1]
        return {"database": url, "inbox": str(self.inbox_root), "timezone": self.timezone, "scheduler": self.scheduler_enabled,
                "log_level": self.log_level, "log_json": self.log_json, "team_mode": self.team_mode}


def settings() -> Settings:
    return Settings()
