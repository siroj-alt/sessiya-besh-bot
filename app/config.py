from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_MODELS = {"gemini": "gemini-3.8-flash", "claude": "claude-sonnet-5-5"}
# Bepul rejada har bir modelning o‘z kvotasi bor: asosiy model kvotasi tugasa shularga o‘tiladi
DEFAULT_FALLBACKS = {
    "gemini": ("gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"),
    "claude": (),
}
KEY_VARS = {"gemini": "GEMINI_API_KEY", "claude": "ANTHROPIC_API_KEY"}


def _ids(value: str) -> frozenset[int]:
    return frozenset(int(x) for x in value.replace(" ", "").split(",") if x.strip().lstrip("-").isdigit())


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    try:
        return max(0, int(raw)) if raw else default
    except ValueError:
        raise RuntimeError(f"{name} butun son bo‘lishi kerak (hozir: {raw!r})") from None


@dataclass(frozen=True)
class Settings:
    bot_token: str
    ai_provider: str
    ai_api_key: str
    ai_model: str
    ai_fallbacks: tuple[str, ...]
    admin_ids: frozenset[int]
    daily_limit: int
    light_limit: int
    ref_reward: int
    ref_welcome: int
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
    raw_fb = os.getenv("AI_FALLBACK_MODELS")
    if raw_fb is None:
        fallbacks = DEFAULT_FALLBACKS[provider]
    elif raw_fb.strip().lower() in ("", "none", "off", "-"):
        fallbacks = ()
    else:
        fallbacks = tuple(m.strip() for m in raw_fb.split(",") if m.strip())
    fallbacks = tuple(m for m in dict.fromkeys(fallbacks) if m != model)

    data_dir = Path(os.getenv("DATA_DIR", "./data")).resolve()
    return Settings(
        bot_token=token,
        ai_provider=provider,
        ai_api_key=api_key,
        ai_model=model,
        ai_fallbacks=fallbacks,
        admin_ids=_ids(os.getenv("ADMIN_IDS", "")),
        daily_limit=_int("DAILY_LIMIT", 3),
        light_limit=_int("LIGHT_LIMIT", 15),
        ref_reward=_int("REF_REWARD", 2),
        ref_welcome=_int("REF_WELCOME", 1),
        max_parallel_ai=_int("MAX_PARALLEL_AI", 3),
        db_path=data_dir / "bot.sqlite3",
        out_dir=data_dir / "out",
    )
