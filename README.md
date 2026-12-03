# sessiyabeshbot — talabalar uchun Telegram bot

Referat, mustaqil ish, taqdimot tayyorlaydi va oraliq nazoratga yordam beradi.
Matnni AI yozadi (**Gemini — bepul reja bor**, yoki Claude), fayllarni (DOCX / PPTX) bot o‘zi yig‘adi.

## Imkoniyatlar
| Bo‘lim | Natija |
|---|---|
| 📄 Referat | DOCX: titul, reja, kirish, 3–7 bo‘lim (kichik sarlavhalar bilan), xulosa, adabiyotlar. Times New Roman 14, 1.5 oraliq, GOST uslubidagi chekkalar, sahifa raqami |
| 📝 Mustaqil ish | Xuddi shunday, lekin misollar va amaliy qism ko‘proq |
| 📊 Taqdimot | PPTX 16:9: titul, reja, mazmun slaydlari, rahmat. Har slaydda gapirish uchun **izoh (notes)** |
| ✅ Oraliq nazorat | Talaba ikkitadan birini tanlaydi: **🧪 Test** — test rasmini (bir necha sahifa bo‘lsa hammasini, ko‘pi bilan 6 ta) yuboradi, bot `Javoblar:` ro‘yxatini chiqaradi (`1) B — qisqa sabab`, ishonchi past javoblar belgilanadi). **📝 Yozma ish** — fan, mavzu va rejani kiritadi, bot reja bandlari bo‘yicha yozma javobni DOCX qilib beradi (reja bo‘lmasa o‘zi tuzadi; hajmi 2/4/6 bet) |

Tillar: o‘zbekcha (lotin), ruscha, inglizcha. Titul varag‘i uchun universitet/guruh/talaba/o‘qituvchi kiritiladi (ixtiyoriy).

## Ishga tushirish
1. **Telegram token:** @BotFather → `/newbot` → token.
2. **AI kalit (bittasi yetarli):**
   - Gemini (bepul): https://aistudio.google.com/apikey → *Create API key* → `GEMINI_API_KEY`
   - Claude (pullik): https://console.anthropic.com → API Keys, Billing’da balans → `ANTHROPIC_API_KEY`, `AI_PROVIDER=claude`
3. ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env      # BOT_TOKEN va AI kalitni to‘ldiring
   python -m app.main
   ```
4. Telegramda botga `/start` yuboring. O‘zingizning ID ingizni (@userinfobot) `ADMIN_IDS` ga yozsangiz, limitsiz sinab ko‘rasiz va `/stats` ishlaydi.

Bot long-polling bilan ishlaydi (webhook shart emas). Docker: `docker build -t sessiyabeshbot . && docker run --env-file .env -v $(pwd)/data:/data sessiyabeshbot`.
Northflank/Railway kabi joyda **worker** (port ochilmaydigan servis) sifatida ishga tushiring, kalitlarni *Environment variables* ga kiriting va `/data` ga doimiy disk ulang.

## Muhim sozlamalar
- `AI_PROVIDER` — `gemini` (default) yoki `claude`. `AI_MODEL` — model nomi (bo‘sh bo‘lsa default).
- `DAILY_LIMIT` — kuniga nechta bepul buyurtma (default 3). Xato yoki AI band bo‘lib tugagan urinish hisoblanmaydi.
- `ADMIN_IDS` — limitsiz foydalanadigan ID lar; `/stats` buyrug‘i faqat ularga.
- `MAX_PARALLEL_AI` — bir vaqtda AI ga ketadigan so‘rovlar (bepul Gemini limiti uchun 2–3).

## Gemini bepul rejasi haqida
- Chegaralar bor (daqiqa/kun bo‘yicha); oshib ketsa bot avtomatik kutib qayta urinadi, baribir bo‘lmasa foydalanuvchiga «band» xabari beradi va limit sarflanmaydi.
- Bepul rejada kiritilgan ma’lumot Google tomonidan mahsulotni yaxshilashda ishlatilishi mumkin.
- Ko‘p foydalanuvchi bo‘lsa Gemini’da billing yoqing yoki `AI_PROVIDER=claude` ga o‘ting — kodga tegish shart emas.

## Tuzilma
```
app/
  main.py           ishga tushirish
  handlers.py       menyu, buyurtma bosqichlari (FSM), fon vazifasi, limit
  pipeline.py       buyurtma -> fayl (handlerlardan mustaqil)
  ai.py             AI qatlami: Gemini va Claude (matn, rasm, tuzilmali javob, qayta urinish)
  db.py             SQLite: foydalanuvchilar, buyurtmalar, kunlik limit
  generators/       document (referat/mustaqil), written (yozma ish), exam (test javoblari), docx_builder, presentation
tests/smoke.py      soxta AI bilan fayl generatorlarini tekshiradi (tarmoq kerak emas)
tests/test_ai.py    AI qatlami va sozlamalar mantig‘ini tekshiradi (tarmoq kerak emas)
tests/test_flow.py  buyurtma oqimlarini (referat, yozma ish, test, limit, xatolar) soxta Telegram bilan tekshiradi
```

## Keyingi qadamlar (to‘lov)
Hozir hammasi bepul, faqat kunlik limit bor. To‘lov qo‘shish uchun `handlers._left()` ni
o‘zgartirasiz (Click/Payme to‘lovidan keyin balans yoki obuna tekshiruvi) — boshqa joyga tegish shart emas.

## Sifat bo‘yicha eslatma
Model adabiyotlar ro‘yxatini faqat aniq bilgan manbalardan tuzishga majbur qilinadi, lekin baribir
xato bo‘lishi mumkin — bot har fayl bilan foydalanuvchiga tekshirishni eslatadi.
