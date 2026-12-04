"""AI qatlami: Claude yoki Gemini. Generatorlar faqat AIClient interfeysiga tayanadi."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
import re
import time
from typing import Any, Awaitable, Callable, Protocol, Sequence, TypeVar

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
MAX_WAIT_S = 45.0  # server shundan uzoqroq kutishni so‘rasa, kutib o‘tirmay boshqa modelga o‘tamiz
AI_CALL_TIMEOUT_S = 150.0  # bitta AI so‘rovi osilib qolsa — kutmaymiz, qayta urinamiz yoki boshqa modelga o‘tamiz
MODEL_COOLDOWN_S = 3600.0  # kunlik kvotasi tugagan model shuncha vaqt chetlab o‘tiladi


class _SwitchModel(Exception):
    """Bu modelda hozir ishlab bo‘lmaydi (kunlik kvota tugagan, model topilmadi) — keyingisiga o‘tish kerak."""

    def __init__(self, reason: str, cooldown: bool) -> None:
        super().__init__(reason)
        self.cooldown = cooldown


def _status(exc: BaseException) -> int | None:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    return None


def _error_text(exc: BaseException) -> str:
    parts = [str(exc)]
    details = getattr(exc, "details", None)
    if details:
        parts.append(str(details))
    return " ".join(parts)


def _retry_after(text: str) -> float | None:
    """Gemini 429 xabaridagi «Please retry in 34.5s» yoki retryDelay: '34s' qiymatini o‘qiydi."""
    m = re.search(r"retry in ([\d.]+)\s*s", text, re.IGNORECASE) or re.search(
        r"retryDelay['\"]?\s*[:=]\s*['\"]?([\d.]+)s", text
    )
    try:
        return float(m.group(1)) if m else None
    except ValueError:
        return None


def _quota_exhausted(text: str) -> bool:
    """Kunlik (yoki umuman berilmagan, limit: 0) kvota — kutish foyda bermaydi."""
    t = text.lower()
    return "perday" in t or "per day" in t or "per_day" in t or re.search(r"limit:\s*0\b", t) is not None


async def _retry(fn: Callable[[], Awaitable[T]], attempts: int = 4, base_delay: float = 3.0) -> T:
    """Vaqtincha xatolarda (429/5xx) kutib, qayta urinadi. Tugasa AIBusy ko‘taradi.

    Kunlik kvota tugagani yoki model topilmagani aniq bo‘lsa — darhol _SwitchModel (kutish befoyda)."""
    for i in range(attempts):
        try:
            return await fn()
        except AIError:
            raise
        except Exception as exc:
            code = 504 if isinstance(exc, TimeoutError) else _status(exc)
            text = f"javob {AI_CALL_TIMEOUT_S:.0f} s ichida kelmadi" if isinstance(exc, TimeoutError) else _error_text(exc)
            if code == 404:
                raise _SwitchModel(f"model topilmadi: {text[:300]}", cooldown=True) from exc
            if code not in RETRY_CODES:
                raise
            if code == 429 and _quota_exhausted(text):
                raise _SwitchModel(f"kvota tugagan: {text[:300]}", cooldown=True) from exc
            hinted = _retry_after(text) if code == 429 else None
            if hinted is not None and hinted > MAX_WAIT_S:
                raise _SwitchModel(f"{hinted:.0f} s kutish so‘raldi", cooldown=False) from exc
            if i == attempts - 1:
                raise AIBusy(f"AI xizmati band (kod {code}): {text[:300]}") from exc
            delay = (hinted + 1.0) if hinted is not None else base_delay * (2**i) + random.random()
            log.warning("AI vaqtincha xato (kod %s), %.1f s dan keyin qayta uriniladi: %s", code, delay, text[:200])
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
    """Google Gemini (rasmiy `google-genai` SDK). Bepul rejada ham ishlaydi.

    Bepul rejada har bir model uchun alohida kunlik/daqiqalik kvota bor. Asosiy model kvotasi tugasa,
    zaxira modellarga (fallbacks) navbat bilan o‘tadi; kvotasi tugagan model bir soat chetlab o‘tiladi."""

    def __init__(self, api_key: str, model: str, max_parallel: int = 4, fallbacks: Sequence[str] = ()) -> None:
        from google import genai  # kechiktirilgan import

        self._client = genai.Client(api_key=api_key)
        self._init_models(model, fallbacks)
        self._sem = asyncio.Semaphore(max_parallel)

    def _init_models(self, model: str, fallbacks: Sequence[str]) -> None:
        self._models = [model] + [m for m in dict.fromkeys(fallbacks) if m and m != model]
        self._cooldown: dict[str, float] = {}

    @property
    def _model(self) -> str:
        return self._models[0]

    async def _generate_raw(
        self,
        model: str,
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
        resp = await self._client.aio.models.generate_content(model=model, contents=contents, config=config)
        text = (resp.text or "").strip()
        if not text:
            reason = ""
            if resp.candidates:
                reason = str(getattr(resp.candidates[0], "finish_reason", ""))
            raise AIError(f"Gemini bo‘sh javob qaytardi {reason}".strip())
        return text

    def _order(self) -> list[str]:
        now = time.monotonic()
        ready = [m for m in self._models if self._cooldown.get(m, 0.0) <= now]
        resting = [m for m in self._models if m not in ready]
        return ready + resting  # hammasi «dam olayotgan» bo‘lsa ham baribir urinib ko‘ramiz

    async def _generate(self, system, contents, max_tokens, json_mode) -> str:
        async with self._sem:
            last: Exception | None = None
            for model in self._order():
                try:
                    return await _retry(
                        lambda m=model: asyncio.wait_for(
                            self._generate_raw(m, system, contents, max_tokens, json_mode), AI_CALL_TIMEOUT_S
                        ),
                        attempts=3,
                    )
                except _SwitchModel as exc:
                    if exc.cooldown:
                        self._cooldown[model] = time.monotonic() + MODEL_COOLDOWN_S
                    log.warning("Gemini %s ishlamadi (%s) — keyingi modelga o‘tiladi", model, exc)
                    last = exc
                except AIBusy as exc:
                    log.warning("Gemini %s band — keyingi modelga o‘tiladi: %s", model, exc)
                    last = exc
            raise AIBusy(f"Barcha Gemini modellari band yoki kvotasi tugagan: {last}") from last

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


def create_ai(
    provider: str, api_key: str, model: str, max_parallel: int, fallbacks: Sequence[str] = ()
) -> AIClient:
    if provider == "gemini":
        return GeminiAI(api_key, model, max_parallel, fallbacks)
    if provider == "claude":
        return ClaudeAI(api_key, model, max_parallel)
    raise ValueError(f"Noma’lum AI_PROVIDER: {provider} (gemini yoki claude bo‘lishi kerak)")
