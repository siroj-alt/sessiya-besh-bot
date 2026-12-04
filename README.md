# sessiyabeshbot — talabalar uchun Telegram bot

Referat, mustaqil ish, taqdimot tayyorlaydi, oraliq nazoratga, ma’ruza va masalalarga yordam beradi.
Matnni AI yozadi (**Gemini — bepul reja bor**, yoki Claude), fayllarni (DOCX / PPTX) bot o‘zi yig‘adi.
Interfeys o‘zbekcha; hujjat tillari: o‘zbekcha (lotin), ruscha, inglizcha.

## Imkoniyatlar
| Bo‘lim | Natija |
|---|---|
| 📄 Referat / 📝 Mustaqil ish | Hajm tugmadan yoki qo‘lda (5–30 bet). DOCX: titul, reja, kirish, bo‘limlar, xulosa, adabiyotlar. Times New Roman 14, 1.5 oraliq, sahifa raqami |
| 📊 Taqdimot | PPTX 16:9, slaydlar soni tugmadan yoki **qo‘lda (6–30)**, ma’lumot miqdori **Kam / O‘rtacha / Ko‘p**, **5 ta mavzu** (ko‘k, yashil, qora, qizil, binafsha), har slaydda izoh. Mavzuni tayyor taqdimotdan keyin ham AI sarflamasdan almashtirish mumkin |
| ✅ Oraliq nazorat | **Test** — rasm(lar)dan javoblar ro‘yxati; **Yozma** — fan + mavzu + reja → javoblar DOCX |
| 📚 Ma’ruzadan | PDF/DOCX/PPTX/TXT yuboriladi → **konspekt**, **shpargalka** (2 ustun), **savol-javob**, **Telegram quiz** (poll) |
| 🧠 Savol / masala | Matn, rasm yoki **ovozli xabar** bilan masala yechish (ovoz faqat Gemini’da) |
| 🛠 Asboblar | Himoya savollari, tarjima (uzun matn ham), adabiyotlar ro‘yxatini GOST / APA 7 / MLA 9 uslubiga keltirish, quiz |
| ✏️ Tahrirlash | Natija tagida: qisqaroq / batafsilroq / soddaroq; himoya savollari |
| 📂 Mening ishlarim | Oxirgi 20 ta ish — qayta yuklab olish (AI sarflamasdan) |
| 🎁 Bonus / referal | Do‘stni taklif qilsangiz bonus buyurtmalar; kanalga obuna bo‘lgani uchun bonus |

## Limitlar
- **Og‘ir** xizmatlar (referat, mustaqil ish, taqdimot, yozma ish) — `DAILY_LIMIT`, tugasa **bonus** ishlatiladi.
- **Yengil** xizmatlar (konspekt, shpargalka, savol-javob, quiz, tarjima, ...) — alohida `LIGHT_LIMIT`.
- Yangilanish — Toshkent vaqti bilan yarim tunda. Xato bilan tugagan urinish sarflanmaydi (bonus ham qaytariladi). Adminlarga limit yo‘q.
- **Referal:** taklif qilingan odam birinchi og‘ir ishini muvaffaqiyatli tugatgach, taklif qilgan odamga `REF_REWARD` bonus (bir marta). Yangi kelganga darhol `REF_WELCOME`.

## Admin paneli (`/admin`)
`ADMIN_IDS` dagi foydalanuvchilar uchun. Ichida:
- **📢 Kanallar** — obuna kanallarini qo‘shish/o‘chirish; har biri uchun «🔒 majburiy obuna», «🎁 obuna bonusi», to‘xtatish/yoqish, havolani o‘zgartirish.
- **⚙️ Limitlar va bonuslar** — kunlik limit, yengil limit, referal bonuslari (bot ichidan o‘zgaradi, qayta ishga tushirish shart emas; `.env` dagi qiymatni bosib o‘tadi).
- **📊 Statistika** (`/stats`), **📨 Xabar yuborish** (hammaga, tasdiqlash bilan).
- `/give <user_id> <soni>` — foydalanuvchiga bonus berish.

### Obuna kanalini qo‘shish
1. **Botni kanalga ADMINISTRATOR qiling** (a’zolarni ko‘rish huquqi bilan). Aks holda Telegram a’zolikni tekshirishga ruxsat bermaydi — bunday holda bot foydalanuvchini to‘smaydi, lekin tekshiruv ishlamaydi.
2. Botda `/admin` → 📢 Kanallar → ➕ Kanal qo‘shish. Kanalni **postini forward qiling**, yoki `@username`, `https://t.me/...`, `-100...` ID yuboring.
3. Yopiq kanalda taklif havolasini bot o‘zi yaratadi (yoki o‘zingiz yuborasiz).
4. Majburiy kanal bo‘lsa, a’zo bo‘lmaganlar botdan foydalana olmaydi (adminlardan tashqari). Bonusli kanal — a’zo bo‘lib «🎁 Bonus» orqali bir marta bonus oladi.
5. Tekshirish: `/admin` → 📢 Kanallar → **🩺 Majburiy obunani tekshirish** — har kanal bo‘yicha bot adminmi, havola bormi, va oddiy foydalanuvchi ko‘radigan xabar namunasi. Adminlarga talab ko‘rsatilmaydi, shuning uchun haqiqiy sinovni boshqa akkauntdan qiling.

## Ishga tushirish
1. **Telegram token:** @BotFather → `/newbot` → token.
2. **AI kalit (bittasi yetarli):**
   - Gemini (bepul): https://aistudio.google.com/apikey → `GEMINI_API_KEY`
   - Claude (pullik): https://console.anthropic.com → `ANTHROPIC_API_KEY`, `AI_PROVIDER=claude`
3. ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env      # BOT_TOKEN, AI kalit va ADMIN_IDS ni to‘ldiring
   python -m app.main
   ```
4. Telegramda `/start`. ID ingizni (@userinfobot) `ADMIN_IDS` ga yozing.

Bot long-polling bilan ishlaydi. Docker: `docker build -t sessiyabeshbot . && docker run --env-file .env -v $(pwd)/data:/data sessiyabeshbot`.
Northflank/Railway’da **worker** (port ochilmaydigan) servis, *Build context* `/`, kalitlar *Environment variables* ga, `/data` ga doimiy disk.

## Sozlamalar (.env)
`AI_PROVIDER`, `AI_MODEL`, `AI_FALLBACK_MODELS`, `ADMIN_IDS`, `DAILY_LIMIT` (3), `LIGHT_LIMIT` (15), `REF_REWARD` (2), `REF_WELCOME` (1), `MAX_PARALLEL_AI` (3), `DATA_DIR`. Tafsilot — `.env.example`.

## Gemini bepul rejasi
Har bir modelning o‘z daqiqalik va kunlik kvotasi bor. Bot shunday ishlaydi:
- daqiqalik chegara (429) — Google aytgan vaqtcha kutib qayta urinadi (45 soniyadan uzoq bo‘lsa kutmaydi);
- kunlik kvota tugasa yoki model topilmasa — darhol keyingi zaxira modelga o‘tadi (`AI_FALLBACK_MODELS`), u modelni bir soat chetlab o‘tadi;
- hamma modellar band bo‘lsa — foydalanuvchiga «band» deydi va limit sarflanmaydi. Sababi serverning loglarida yoziladi. Bepul rejada ma’lumot Google tomonidan ishlatilishi mumkin. Ko‘p foydalanuvchida billing yoqing yoki `AI_PROVIDER=claude`.

## Tuzilma
```
app/
  main.py          ishga tushirish, middleware va routerlar
  config.py        .env sozlamalari
  ai.py            AI qatlami: Gemini / Claude (matn, rasm, audio, tuzilmali javob, qayta urinish)
  db.py            SQLite: foydalanuvchilar, buyurtmalar (+payload), kanallar, sozlamalar
  billing.py       limit, bonus hisobi
  subs.py          kanal a’zoligini tekshirish va kanal qo‘shish
  middlewares.py   obuna darvozasi + referal havolasi
  pipeline.py      buyurtma -> fayl, qayta chizish, tahrirlash
  handlers/        menu, orders, extras, results, admin, fallback
  generators/      document, written, exam, study, presentation, docx_builder, files, serialize
tests/             test_ai, test_core, test_flow, smoke (tarmoq kerak emas, soxta AI va Telegram bilan)
```
Testlar: `python -m tests.test_ai && python -m tests.test_core && python -m tests.test_flow && python -m tests.smoke`.

## Sifat haqida eslatma
Adabiyotlar ro‘yxati va test javoblarida xato bo‘lishi mumkin — bot har faylda tekshirishni eslatadi.
Haqiqiy aiogram / Gemini / Claude chaqiruvlari sinov muhitida tarmoqsiz tekshirilgan (soxta ob’ektlar bilan); birinchi ishga tushirishda real sinov qiling.

## To‘lov (keyingi qadam)
Hozir hammasi bepul. To‘lov qo‘shish uchun `billing.py` dagi limit/bonus mantig‘iga Click/Payme balansini ulaysiz.
