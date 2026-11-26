import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    openai_api_key: str
    openai_model: str
    openai_base_url: str | None
    max_file_bytes: int
    monitor_database_url: str | None
    monitor_sql_query: str | None

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip(),
            openai_base_url=os.getenv("OPENAI_BASE_URL", "").strip() or None,
            max_file_bytes=20 * 1024 * 1024,
            monitor_database_url=os.getenv("MONITOR_DATABASE_URL", "").strip() or None,
            monitor_sql_query=os.getenv("MONITOR_SQL_QUERY", "").strip() or None,
        )


settings = Settings.from_env()
