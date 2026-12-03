from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_MODELS = {"gemini": "gemini-3.8-flash", "claude": "claude-sonnet-5-5"}
KEY_VARS = {"gemini": "GEMINI_API_KEY", "claude": "ANTHROPIC_API_KEY"}


def _ids(value: str) -> frozenset[int]:
    return frozenset(int(x) for x in value.replace(" ", "").split(",") if x.strip().lstrip("-").isdigit())


@dataclass(frozen=True)
class Settings:
    bot_token: str
    ai_provider: str
    ai_api_key: str
    ai_model: str
    admin_ids: frozenset[int]
    daily_limit: int
    max_parallel_ai: int
    db_path: Path
    out_dir: Path


def load_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN ko‘rsatilmagan (.env faylini tekshiring)")

    provider = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    if provider not in KEY_VARS:
        raise RuntimeError("AI_PROVIDER faqat 'gemini' yoki 'claude' bo‘lishi mumkin")
    key_var = KEY_VARS[provider]
    api_key = os.getenv(key_var, "").strip()
    if not api_key:
        raise RuntimeError(f"{key_var} ko‘rsatilmagan (.env faylini tekshiring)")
    model = os.getenv("AI_MODEL", "").strip() or DEFAULT_MODELS[provider]

    data_dir = Path(os.getenv("DATA_DIR", "./data")).resolve()
    return Settings(
        bot_token=token,
        ai_provider=provider,
        ai_api_key=api_key,
        ai_model=model,
        admin_ids=_ids(os.getenv("ADMIN_IDS", "")),
        daily_limit=int(os.getenv("DAILY_LIMIT", "3")),
        max_parallel_ai=int(os.getenv("MAX_PARALLEL_AI", "3")),
        db_path=data_dir / "bot.sqlite3",
        out_dir=data_dir / "out",
    )
