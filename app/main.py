from __future__ import annotations

import asyncio
import logging
import time

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from .ai import create_ai
from .config import load_settings
from .db import Database
from .handlers import routers
from .middlewares import GateMiddleware
from .recovery import recover_orphans


def _cleanup_old_files(out_dir, max_age_s: int = 3600) -> None:
    """Oldingi ishga tushishdan qolgan vaqtinchalik fayllarni o‘chiradi."""
    out_dir.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for f in out_dir.glob("*"):
        try:
            if f.is_file() and now - f.stat().st_mtime > max_age_s:
                f.unlink()
        except OSError:
            pass


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    _cleanup_old_files(settings.out_dir)

    db_existed = settings.db_path.exists()
    db = Database(settings.db_path)
    counts = await db.counts()
    if db_existed:
        logging.info(
            "Baza: %s (mavjud) — foydalanuvchilar: %d, kanallar: %d, buyurtmalar: %d",
            settings.db_path, counts["users"], counts["channels"], counts["orders"],
        )
    else:
        logging.warning(
            "Baza: %s YANGI yaratildi. Agar bu birinchi ishga tushish bo‘lmasa — %s papkaga doimiy disk "
            "(volume) ulanmagan: har deployda foydalanuvchilar, kanallar va bonuslar o‘chib ketadi!",
            settings.db_path, settings.db_path.parent,
        )
    ai = create_ai(
        settings.ai_provider, settings.ai_api_key, settings.ai_model, settings.max_parallel_ai, settings.ai_fallbacks
    )

    bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    gate = GateMiddleware()
    dp.message.outer_middleware(gate)  # foydalanuvchini yozadi, taklifni qayd etadi, majburiy obunani tekshiradi
    dp.callback_query.outer_middleware(gate)
    for r in routers:
        dp.include_router(r)

    # Yangilanish paytida foydalanuvchilar yozgan xabarlar yo‘qolmasin (avval tashlab yuborilardi)
    await bot.delete_webhook(drop_pending_updates=False)
    # Oldingi jarayon o‘ldirilgan bo‘lsa (deploy, xato), uning chala ishlarini yopamiz va egalariga aytamiz
    await recover_orphans(bot, db, "bot qayta ishga tushdi")

    async def on_shutdown() -> None:
        # Deploy jarayonni to‘xtatayotganda: hali ishlayotgan buyurtmalar egalariga darhol xabar beramiz
        try:
            await asyncio.wait_for(recover_orphans(bot, db, "bot to‘xtatildi"), 8)
        except Exception:
            logging.exception("To‘xtashda chala buyurtmalarni yopib bo‘lmadi")

    dp.shutdown.register(on_shutdown)
    logging.info(
        "Bot ishga tushdi (AI: %s, model: %s, zaxira: %s)",
        settings.ai_provider,
        settings.ai_model,
        ", ".join(settings.ai_fallbacks) or "yo‘q",
    )
    await dp.start_polling(bot, db=db, ai=ai, settings=settings)


if __name__ == "__main__":
    asyncio.run(main())
