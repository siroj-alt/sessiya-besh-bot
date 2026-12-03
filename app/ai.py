"""AI qatlami: Claude yoki Gemini. Generatorlar faqat AIClient interfeysiga tayanadi."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
import re
from typing import Any, Awaitable, Callable, Protocol, TypeVar

log = logging.getLogger(__name__)
T = TypeVar("T")


class AIError(RuntimeError):
    """AI javob bermadi yoki javob yaroqsiz."""


class AIBusy(AIError):
    """Limit tugagan yoki xizmat band (429/503/529) — birozdan keyin qayta urinish kerak."""


class AIUnsupported(AIError):
    """Tanlangan AI provayder bu turdagi kirishni (masalan, ovoz) qo‘llab-quvvatlamaydi."""


class AIClient(Protocol):
    async def text(
        self,
        system: str,
        user: str,
        max_tokens: int,
        images: list[tuple[bytes, str]] | None = None,  # (bayt, mime): rasm yoki audio (faqat Gemini)
    ) -> str: ...

    async def structured(
        self,
        system: str,
        user: str,
        tool_name: str,
        description: str,
        schema: dict[str, Any],
        max_tokens: int,
    ) -> dict[str, Any]: ...


RETRY_CODES = {429, 500, 502, 503, 504, 529}


def _status(exc: BaseException) -> int | None:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    return None


async def _retry(fn: Callable[[], Awaitable[T]], attempts: int = 4, base_delay: float = 3.0) -> T:
    """Vaqtincha xatolarda (429/5xx) kutib, qayta urinadi. Tugasa AIBusy ko‘taradi."""
    for i in range(attempts):
        try:
            return await fn()
        except AIError:
            raise
        except Exception as exc:
            code = _status(exc)
            if code not in RETRY_CODES:
                raise
            if i == attempts - 1:
                raise AIBusy(f"AI xizmati band (kod {code})") from exc
            delay = base_delay * (2**i) + random.random()
            log.warning("AI vaqtincha xato (kod %s), %.1f s dan keyin qayta uriniladi", code, delay)
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")


def parse_json_object(text: str) -> dict[str, Any]:
    """Model ba’zan JSON atrofiga ```json``` yoki izoh qo‘shadi — shuni olib tashlab o‘qiydi."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("JSON topilmadi")
    obj = json.loads(text[start : end + 1])
    if not isinstance(obj, dict):
        raise ValueError("JSON obyekt emas")
    return obj


# ----------------------------------------------------------------------- Claude

class ClaudeAI:
    def __init__(self, api_key: str, model: str, max_parallel: int = 4) -> None:
        from anthropic import AsyncAnthropic  # kechiktirilgan import: testlarda SDK shart emas

        self._client = AsyncAnthropic(api_key=api_key, max_retries=3, timeout=180.0)
        self._model = model
        self._sem = asyncio.Semaphore(max_parallel)

    async def _create(self, **kwargs):
        async with self._sem:
            try:
                return await self._client.messages.create(model=self._model, **kwargs)
            except Exception as exc:
                if _status(exc) in RETRY_CODES:  # SDK o‘zi ham qayta urinib ko‘rgan
                    raise AIBusy(f"Claude band (kod {_status(exc)})") from exc
                raise

    async def text(
        self,
        system: str,
        user: str,
        max_tokens: int,
        images: list[tuple[bytes, str]] | None = None,
    ) -> str:
        content: list[dict[str, Any]] = []
        for data, media_type in images or []:
            if not media_type.startswith("image/"):
                raise AIUnsupported(f"Claude {media_type} turini qabul qilmaydi")
            content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": media_type,
                        "data": base64.standard_b64encode(data).decode("ascii"),
                    },
                }
            )
        content.append({"type": "text", "text": user})

        resp = await self._create(
            system=system,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": content}],
        )
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
        if not text:
            raise AIError("Model bo‘sh javob qaytardi")
        return text

    async def structured(
        self,
        system: str,
        user: str,
        tool_name: str,
        description: str,
        schema: dict[str, Any],
        max_tokens: int,
    ) -> dict[str, Any]:
        resp = await self._create(
            system=system,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": user}],
            tools=[{"name": tool_name, "description": description, "input_schema": schema}],
            tool_choice={"type": "tool", "name": tool_name},
        )
        if resp.stop_reason == "max_tokens":
            raise AIError("Javob uzilib qoldi (max_tokens)")
        for block in resp.content:
            if getattr(block, "type", "") == "tool_use" and block.name == tool_name:
                return dict(block.input)
        raise AIError("Model tuzilmali javob qaytarmadi")


# ----------------------------------------------------------------------- Gemini

class GeminiAI:
    """Google Gemini (rasmiy `google-genai` SDK). Bepul rejada ham ishlaydi."""

    def __init__(self, api_key: str, model: str, max_parallel: int = 4) -> None:
        from google import genai  # kechiktirilgan import

        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._sem = asyncio.Semaphore(max_parallel)

    async def _generate_raw(
        self,
        system: str,
        contents: list[Any],
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        """Gemini SDK ga tegadigan YAGONA joy. Qaytaradi: javob matni."""
        from google.genai import types

        # Gemini'da max_output_tokens "fikrlash" tokenlarini ham o‘z ichiga oladi — zaxira qo‘shamiz
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=min(60000, max_tokens * 2 + 6000),
            response_mime_type="application/json" if json_mode else None,
        )
        resp = await self._client.aio.models.generate_content(
            model=self._model, contents=contents, config=config
        )
        text = (resp.text or "").strip()
        if not text:
            reason = ""
            if resp.candidates:
                reason = str(getattr(resp.candidates[0], "finish_reason", ""))
            raise AIError(f"Gemini bo‘sh javob qaytardi {reason}".strip())
        return text

    async def _generate(self, system, contents, max_tokens, json_mode) -> str:
        async with self._sem:
            return await _retry(lambda: self._generate_raw(system, contents, max_tokens, json_mode))

    async def text(
        self,
        system: str,
        user: str,
        max_tokens: int,
        images: list[tuple[bytes, str]] | None = None,
    ) -> str:
        contents: list[Any] = []
        if images:
            from google.genai import types

            contents.extend(types.Part.from_bytes(data=data, mime_type=mt) for data, mt in images)
        contents.append(user)
        return await self._generate(system, contents, max_tokens, json_mode=False)

    async def structured(
        self,
        system: str,
        user: str,
        tool_name: str,
        description: str,
        schema: dict[str, Any],
        max_tokens: int,
    ) -> dict[str, Any]:
        prompt = (
            f"{user}\n\nReturn ONLY one JSON object that matches this JSON Schema "
            f"(no prose, no code fences). Purpose: {description}\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        for attempt in (1, 2):
            text = await self._generate(system, [prompt], max_tokens, json_mode=True)
            try:
                return parse_json_object(text)
            except ValueError as exc:  # json.JSONDecodeError ham ValueError
                log.warning("Gemini yaroqsiz JSON qaytardi (urinish %s): %s", attempt, exc)
        raise AIError("Gemini yaroqsiz JSON qaytardi")


def create_ai(provider: str, api_key: str, model: str, max_parallel: int) -> AIClient:
    if provider == "gemini":
        return GeminiAI(api_key, model, max_parallel)
    if provider == "claude":
        return ClaudeAI(api_key, model, max_parallel)
    raise ValueError(f"Noma’lum AI_PROVIDER: {provider} (gemini yoki claude bo‘lishi kerak)")
