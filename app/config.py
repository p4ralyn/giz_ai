import os
from dataclasses import dataclass
from pathlib import Path

ENV_FILE = Path(__file__).parent.parent / ".env"


@dataclass(frozen=True)
class Settings:
    llm_mode: str = "auto"  # auto | gemini | mock
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    admin_token: str = ""
    db_path: str = "inquiries.db"
    cors_origins: str = "*"
    rate_limit_per_min: int = 10
    llm_max_concurrent: int = 4
    llm_daily_limit: int = 500


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def load_settings(env_file: Path = ENV_FILE) -> Settings:
    _load_env_file(env_file)
    e = os.environ.get
    return Settings(
        llm_mode=e("LLM_MODE", "auto"),
        gemini_api_key=e("GEMINI_API_KEY", ""),
        gemini_model=e("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        admin_token=e("ADMIN_TOKEN", ""),
        db_path=e("DB_PATH", "inquiries.db"),
        cors_origins=e("CORS_ORIGINS", "*"),
        rate_limit_per_min=int(e("RATE_LIMIT_PER_MIN", "10")),
        llm_max_concurrent=int(e("LLM_MAX_CONCURRENT", "4")),
        llm_daily_limit=int(e("LLM_DAILY_LIMIT", "500")),
    )
