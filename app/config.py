import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    llm_mode: str = "auto"  # auto | gemini | mock
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    admin_token: str = "demo-admin"
    db_path: str = "inquiries.db"
    cors_origins: str = "*"
    rate_limit_per_min: int = 10


def load_settings() -> Settings:
    e = os.environ.get
    return Settings(
        llm_mode=e("LLM_MODE", "auto"),
        gemini_api_key=e("GEMINI_API_KEY", ""),
        gemini_model=e("GEMINI_MODEL", "gemini-3.8-flash"),
        admin_token=e("ADMIN_TOKEN", "demo-admin"),
        db_path=e("DB_PATH", "inquiries.db"),
        cors_origins=e("CORS_ORIGINS", "*"),
        rate_limit_per_min=int(e("RATE_LIMIT_PER_MIN", "10")),
    )
