"""Botdagi barcha foydalanuvchi matnlari (o‘zbek, lotin)."""

BTN_REFERAT = "📄 Referat"
BTN_MUSTAQIL = "📝 Mustaqil ish"
BTN_TAQDIMOT = "📊 Taqdimot"
BTN_EXAM = "✅ Oraliq nazorat"
BTN_LECTURE = "📚 Ma’ruzadan"
BTN_ASK = "🧠 Savol / masala"
BTN_TOOLS = "🛠 Asboblar"
BTN_WORKS = "📂 Mening ishlarim"
BTN_BONUS = "🎁 Bonus"
BTN_PROFILE = "👤 Profil"

MENU_BUTTONS = frozenset(
    {
        BTN_REFERAT, BTN_MUSTAQIL, BTN_TAQDIMOT, BTN_EXAM, BTN_LECTURE,
        BTN_ASK, BTN_TOOLS, BTN_WORKS, BTN_BONUS, BTN_PROFILE,
    }
)

WELCOME = (
    "Salom! 👋 Men talabalar uchun yordamchi botman.\n\n"
    "Tayyorlab beraman:\n"
    "📄 Referat — Word (DOCX) faylda\n"
    "📝 Mustaqil ish — Word (DOCX) faylda\n"
    "📊 Taqdimot — PowerPoint (PPTX) faylda\n"
    "✅ Oraliq nazorat — test (rasm bo‘yicha javoblar) yoki yozma ish\n"
    "📚 Ma’ruzadan — fayl yuboring: konspekt, shpargalka, savol-javob va quiz\n"
    "🧠 Savol / masala — matn, rasm yoki ovozli xabar bilan\n"
    "🛠 Asboblar — himoya savollari, quiz, tarjima, adabiyotlar formati\n"
    "🎁 Bonus — do‘st taklif qiling va qo‘shimcha buyurtma oling\n\n"
    "Kerakli bo‘limni tanlang 👇\n\n"
    "ℹ️ Natija namuna sifatida beriladi. Topshirishdan oldin matnni o‘qib chiqing, "
    "fakt va adabiyotlar ro‘yxatini tekshiring."
)

CANCELLED = "Bekor qilindi. Bo‘limni tanlang 👇"
BUSY = "⏳ Oldingi buyurtmangiz hali tayyor bo‘lmadi. Iltimos, biroz kuting."
LIMIT_REACHED = (
    "Bugungi bepul limit tugadi 🙏\n"
    "Limit har kuni (Toshkent vaqti bilan yarim tundan) yangilanadi.\n\n"
    "🎁 Hoziroq davom etish uchun do‘stlaringizni taklif qiling yoki kanallarga obuna bo‘lib bonus oling."
)
LIGHT_LIMIT_REACHED = (
    "Bugungi yengil amallar limiti tugadi 🙏\n"
    "Limit har kuni (Toshkent vaqti bilan yarim tundan) yangilanadi. Ertaga yana urinib ko‘ring."
)
BTN_GET_BONUS = "🎁 Bonus olish"

ASK_SUBJECT = "Fan nomini yozing.\nMasalan: <i>Pedagogika</i>"
ASK_TOPIC_REFERAT = "Referat mavzusini yozing.\nMasalan: <i>Sun’iy intellektning ta’limdagi o‘rni</i>"
ASK_TOPIC_MUSTAQIL = (
    "Mustaqil ish mavzusini yoki o‘qituvchi bergan topshiriq matnini yozing.\n"
    "Qo‘shimcha talablar bo‘lsa, shu yerga qo‘shing."
)
ASK_TOPIC_TAQDIMOT = "Taqdimot mavzusini yozing.\nMasalan: <i>Fotosintez jarayoni</i>"
ASK_SIZE_PAGES = "Hajmi qancha bo‘lsin?"
ASK_SIZE_SLIDES = "Nechta slayd kerak? Tugmadan tanlang yoki «✍️ Boshqa son» ni bosib o‘zingiz yozing."
BTN_CUSTOM_SIZE = "✍️ Boshqa son"
ASK_SIZE_CUSTOM = "Nechta {unit} kerak? <b>{lo} dan {hi} gacha</b> son yozing.\nMasalan: <i>{example}</i>"
SIZE_BAD = "Iltimos, {lo} dan {hi} gacha bo‘lgan son yozing (masalan: <i>{example}</i>)."
ASK_DENSITY = (
    "Slaydlarda ma’lumot qancha bo‘lsin?\n\n"
    "🔹 <b>Kam</b> — 2–3 ta qisqa punkt, slayd toza va katta yozuvli\n"
    "🔸 <b>O‘rtacha</b> — 3–5 ta punkt (ko‘pchilik uchun mos)\n"
    "🔶 <b>Ko‘p</b> — 5–7 ta batafsil punkt, ta’riflar va misollar bilan"
)
DENSITY_NAMES = {"low": "🔹 Kam", "mid": "🔸 O‘rtacha", "high": "🔶 Ko‘p"}
ASK_LANG = "Qaysi tilda yozilsin?"
ASK_TITUL_DOC = (
    "Titul varag‘i uchun ma’lumot yuboring — <b>har birini yangi qatordan</b>:\n"
    "1) Universitet\n2) Guruh\n3) Ism-familiyangiz\n4) O‘qituvchi\n\n"
    "Masalan:\n<i>Toshkent axborot texnologiyalari universiteti\nDI-21-guruh\nKarimov Siroj\nProf. A. Aliyev</i>\n\n"
    "Kerak bo‘lmasa, «O‘tkazib yuborish» tugmasini bosing."
)
ASK_TITUL_DECK = (
    "Birinchi slayd uchun ma’lumot yuboring — <b>har birini yangi qatordan</b>:\n"
    "1) Universitet\n2) Guruh\n3) Ism-familiyangiz\n4) O‘qituvchi\n\n"
    "Kerak bo‘lmasa, «O‘tkazib yuborish» tugmasini bosing."
)

TOO_SHORT = "Juda qisqa. Iltimos, to‘liqroq yozing."
TOO_LONG = "Juda uzun. Iltimos, {limit} belgidan qisqaroq yozing."
TEXT_ONLY = "Iltimos, matn ko‘rinishida yozing."

STARTED = "⏳ Ish boshlandi. Taxminan 1–3 daqiqa vaqt ketadi, tayyor bo‘lgach fayl shu yerga keladi."
FAILED = (
    "😔 Kechirasiz, fayl tayyorlashda xatolik yuz berdi. Bu urinish limitingizdan hisoblanmadi — "
    "birozdan keyin qayta urinib ko‘ring."
)

FAILED_BUSY = (
    "⏳ Hozir so‘rovlar juda ko‘p, AI xizmati band. Bu urinish limitingizdan hisoblanmadi — "
    "1–2 daqiqadan keyin qayta urinib ko‘ring."
)
FAILED_UNSUPPORTED = (
    "Hozirgi AI sozlamasi bu turdagi faylni (ovozli xabar) qabul qilmaydi. "
    "Savolingizni matn yoki rasm ko‘rinishida yuboring."
)
UNEXPECTED = "Kutilmagan xatolik yuz berdi. Iltimos, menyudan qaytadan boshlang."
PICK_BUTTON = "Iltimos, yuqoridagi tugmalardan birini tanlang yoki /cancel ni bosing."
USE_MENU = "Quyidagi menyudan kerakli bo‘limni tanlang 👇"
STALE_BUTTON = "Bu tugma eskirgan. Menyudan qaytadan boshlang."

DONE_CAPTION = (
    "✅ Tayyor!\n\n"
    "⚠️ Topshirishdan oldin matnni o‘qib chiqing, fakt va raqamlarni tekshiring. "
    "Adabiyotlar ro‘yxati avtomatik tuzilgan — har bir manbaning mavjudligini tekshirib, kerak bo‘lsa o‘zgartiring."
)
DONE_CAPTION_DECK = (
    "✅ Tayyor!\n\n"
    "💡 Har bir slaydning <b>izohlar (notes)</b> qismida gapirib berish uchun matn bor.\n"
    "⚠️ Topshirishdan oldin mazmun va faktlarni tekshiring."
)

EXAM_MENU = "Oraliq nazorat qanday shaklda? Bittasini tanlang 👇"
EXAM_TEST_PROMPT = (
    "🧪 <b>Test</b>\n\n"
    "Test savollarining <b>rasmini</b> yuboring (rasm sifatida, fayl emas). "
    "Test bir necha sahifa bo‘lsa, hammasini ketma-ket yuboring (eng ko‘pi {max} ta). "
    "Savollarni matn qilib yozib yuborsangiz ham bo‘ladi.\n\n"
    "Hammasini yuborib bo‘lgach, «Javoblarni chiqarish» tugmasini bosing.\n"
    "Maslahat: rasm aniq, savol va variantlar to‘liq ko‘rinsin."
)
EXAM_COLLECTED = "✅ Qabul qilindi: {photos} ta rasm, {texts} ta matn. Yana yuboring yoki tugmani bosing."
EXAM_TOO_MANY = "Ko‘pi bilan {max} ta rasm yuborish mumkin. «Javoblarni chiqarish» tugmasini bosing."
EXAM_THINKING = "⏳ Savollar tahlil qilinmoqda, javoblar tayyorlanmoqda…"
EXAM_NEED_CONTENT = "Avval test rasmini yoki matnini yuboring."
EXAM_TEST_FOOTER = "ℹ️ «(ishonch past)» deb belgilangan javoblarni o‘zingiz ham tekshirib ko‘ring."

ASK_WRITTEN_TOPIC = "Yozma ish <b>mavzusini</b> yozing.\nMasalan: <i>Nyuton qonunlari va ularning qo‘llanilishi</i>"
ASK_WRITTEN_PLAN = (
    "Yozma ish <b>rejasini</b> yuboring — har bir bandni yangi qatordan:\n\n"
    "<i>1. Nyutonning birinchi qonuni\n2. Ikkinchi qonun va formulasi\n3. Uchinchi qonun\n4. Amaliy misollar</i>\n\n"
    "Reja bo‘lmasa, quyidagi tugmani bosing — o‘zim tuzaman."
)
ASK_WRITTEN_SIZE = "Javob hajmi qancha bo‘lsin?"
DONE_CAPTION_WRITTEN = (
    "✅ Yozma ish tayyor!\n\n"
    "💡 Matnni o‘qib chiqing, kerak bo‘lsa o‘z so‘zlaringiz bilan qisqartiring yoki to‘ldiring. "
    "Fakt va raqamlarni tekshiring."
)
PHOTO_TOO_BIG = "Rasm juda katta. Iltimos, kichikroq rasm yuboring."

CONFIRM_TITLE = "Buyurtmani tekshiring:"
BTN_GO = "🚀 Boshlash"
BTN_CANCEL = "❌ Bekor qilish"
BTN_SKIP = "O‘tkazib yuborish"
BTN_BACK = "⬅️ Orqaga"

WORK_KIND_ICONS = {"referat": "📄", "mustaqil": "📝", "taqdimot": "📊", "yozma": "✅"}
KIND_NAMES = {
    "referat": "Referat",
    "mustaqil": "Mustaqil ish",
    "taqdimot": "Taqdimot",
    "yozma": "Yozma ish (oraliq nazorat)",
}
LANG_NAMES = {"uz": "🇺🇿 O‘zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}


# ------------------------------------------------------------------ obuna (majburiy kanallar)
SUB_REQUIRED = (
    "Botdan foydalanish uchun avval quyidagi kanallarga obuna bo‘ling, so‘ng "
    "«✅ Obunani tekshirish» tugmasini bosing 👇"
)
BTN_SUB_CHECK = "✅ Obunani tekshirish"
SUB_NOT_YET = "Hali hamma kanalga obuna bo‘lmadingiz. Obuna bo‘lib, qayta tekshiring."
SUB_OK = "✅ Rahmat! Obuna tasdiqlandi."

# ------------------------------------------------------------------ bonus va taklif
BONUS_TITLE = "🎁 <b>Bonus buyurtmalar</b>"
BONUS_BODY = (
    "Bonus buyurtma — kunlik limit tugagach sarflanadi (referat, mustaqil ish, taqdimot, yozma ish uchun).\n\n"
    "Hozir sizda: <b>{bonus}</b> ta bonus.\n\n"
    "👥 <b>Do‘st taklif qiling</b>: do‘stingiz havolangiz orqali kirib, birinchi ishini olgach, sizga <b>+{reward}</b> "
    "bonus beriladi (do‘stingizga ham boshlang‘ich +{welcome}).\n"
    "Taklif qilgan do‘stlaringiz: <b>{friends}</b> ta.\n\n"
    "Sizning havolangiz:\n{link}"
)
BONUS_CHANNELS = "\n\n📢 <b>Kanallarga obuna bo‘ling va bonus oling:</b>"
BTN_SHARE = "📤 Do‘stlarga yuborish"
BTN_CLAIM = "✅ Obunani tekshirish va bonus olish"
SHARE_TEXT = "Referat, mustaqil ish, taqdimot va testlarni tez tayyorlab beradigan bot 👇"
BONUS_CLAIMED = "🎉 Bonus qo‘shildi: +{n}. Hozir sizda {bonus} ta bonus bor."
BONUS_NONE = "Yangi bonus yo‘q: avval kanallarga obuna bo‘ling yoki allaqachon olgansiz."
REF_NEW_FRIEND = "🎉 Do‘stingiz birinchi ishini oldi — sizga +{n} bonus buyurtma berildi!"
REF_WELCOME = "🎁 Do‘stingiz taklifi bilan kirdingiz: sizga +{n} bonus buyurtma berildi."

PROFILE_BODY = "👤 {name}\n\n{left}\n\nTaklif qilgan do‘stlar: {friends}"

# ------------------------------------------------------------------ ma’ruzadan
LECTURE_PROMPT = (
    "📚 <b>Ma’ruzadan</b>\n\n"
    "Ma’ruza materialini yuboring: <b>PDF, DOCX, PPTX yoki TXT</b> fayl, matn, yoki sahifalar <b>rasmi</b> "
    "(eng ko‘pi {photos} ta). Bir nechta narsani ketma-ket yuborsangiz, hammasi birga olinadi.\n\n"
    "Keyin nima tayyorlashni tanlaysiz: konspekt, shpargalka, savol-javob yoki quiz."
)
LECTURE_GOT = "✅ Qabul qilindi: {chars} belgi matn, {photos} ta rasm. Yana yuboring yoki tanlang 👇"
LECTURE_TRUNC = "\n(Matn juda uzun — dastlabki {n} belgisi olinadi.)"
LECTURE_NEED = "Avval ma’ruza faylini, matnini yoki rasmini yuboring."
LECTURE_MORE = "Yana nima tayyorlay? Tanlang yoki boshqa bo‘limga o‘ting 👇"
FILE_TOO_BIG = "Fayl juda katta (15 MB gacha yuboring)."
FILE_BAD_TYPE = "Bu fayl turini o‘qiy olmayman. PDF, DOCX, PPTX yoki TXT yuboring."
NOTES_THINKING = "⏳ Materialni o‘qib, tayyorlayapman…"
NOTES_CAPTION = "📒 Konspekt tayyor. Imtihondan oldin o‘zingiz ham ko‘zdan kechiring."
CHEAT_CAPTION = "📌 Shpargalka tayyor (2 ustunli, chop etishga qulay)."
QA_HEADER = "❓ Savol-javob\n\n"
QUIZ_INTRO = "🧩 Quiz boshlandi — {n} ta savol. Javob variantini tanlang, Telegram o‘zi tekshiradi 👇"

# ------------------------------------------------------------------ savol / masala
ASK_PROMPT = (
    "🧠 <b>Savol / masala</b>\n\n"
    "Savolingizni yoki masalani yuboring: <b>matn</b>, <b>rasm</b> yoki <b>ovozli xabar</b> ko‘rinishida. "
    "Masalani bosqichma-bosqich yechib beraman.\n\n"
    "Yana savol yuborishingiz mumkin. Chiqish uchun menyudan bo‘lim tanlang."
)
ASK_THINKING = "⏳ O‘ylayapman…"

# ------------------------------------------------------------------ asboblar
TOOLS_MENU = "🛠 Qaysi asbob kerak? 👇"
DEFENSE_PROMPT = (
    "🛡 <b>Himoya savollari</b>\n\n"
    "Ish mavzusini (xohlasangiz, fan nomi bilan) yozing. Masalan:\n"
    "<i>Pedagogika — Sun’iy intellektning ta’limdagi o‘rni</i>\n\n"
    "Himoyada beriladigan 10 ta savol va namunaviy javoblarni tayyorlayman."
)
DEFENSE_HEADER = "🛡 Himoya savollari\n\n"
DEFENSE_FOOTER = "ℹ️ Javoblarni o‘z so‘zlaringiz bilan aytishga tayyorlaning."
QUIZ_TOPIC_PROMPT = "🧩 <b>Quiz</b>\n\nMavzuni yozing. Masalan: <i>Fotosintez</i> yoki <i>Python tilida sikllar</i>."
QUIZ_COUNT_PROMPT = "Nechta savol bo‘lsin?"
TRANSLATE_PROMPT = (
    "🌐 <b>Tarjima</b>\n\n"
    "Tarjima qilinadigan <b>matn</b>ni yuboring yoki <b>fayl</b> (DOCX, PDF, PPTX, TXT) yuboring "
    "(taxminan {chars} belgigacha)."
)
TRANSLATE_LANG = "Qaysi tilga tarjima qilay?"
TRANSLATE_CAPTION = "🌐 Tarjima tayyor."
REFS_PROMPT = (
    "📎 <b>Adabiyotlar formati</b>\n\n"
    "Adabiyotlar ro‘yxatini yuboring (har birini yangi qatordan, qanday bo‘lsa shunday). "
    "Men uni tanlangan standartga keltiraman. Yetishmayotgan ma’lumotni o‘zimdan to‘qimayman."
)
REFS_STYLE = "Qaysi standart bo‘yicha?"
REFS_HEADER = "📎 Adabiyotlar ({style})\n\n"
REFS_STYLE_NAMES = {"gost": "GOST", "apa": "APA 7", "mla": "MLA 9"}
TOOL_THINKING = "⏳ Tayyorlayapman…"
TEXT_TOO_LONG_TOOL = "Matn juda uzun (ko‘pi bilan {limit} belgi). Qisqaroq qilib yuboring."

# ------------------------------------------------------------------ natijadan keyingi tugmalar
BTN_SHORTER = "✂️ Qisqaroq"
BTN_LONGER = "📖 Batafsilroq"
BTN_SIMPLER = "🧒 Soddaroq"
BTN_DEFENSE = "🛡 Himoya savollari"
THEME_PICK = "🎨 Dizayn:"
EDIT_CAPTION = "✅ Yangilandi!"
THEME_CAPTION = "🎨 Dizayn almashtirildi (matn o‘zgarmadi)."
ORDER_GONE = "Bu ish topilmadi yoki eskirgan."
NOT_YOURS = "Bu ish sizga tegishli emas."
EDIT_UNSUPPORTED = "Bu ishni tahrirlab bo‘lmaydi."
WORKS_EMPTY = "Hali tayyor ishlaringiz yo‘q. Menyudan bo‘lim tanlang 👇"
WORKS_TITLE = "📂 <b>Mening ishlarim</b>\nOxirgi ishlaringiz — tanlasangiz, fayl qayta yuboriladi (AI sarflanmaydi):"
WORK_SENT = "📂 Fayl qayta tayyorlandi."

# ------------------------------------------------------------------ administrator
ADMIN_ONLY = "Bu bo‘lim faqat administratorlar uchun."


# Bot qayta ishga tushganda (yangilanish/deploy) chala qolgan ish
STOPPED_MARK = "⏹ To‘xtatildi: bot qayta ishga tushdi."
FAILED_RESTART = (
    "⚠️ Bot yangilangani sababli <b>{what}</b> bo‘yicha ishingiz to‘xtab qoldi.\n"
    "Limitingiz sarflanmadi — iltimos, buyurtmani qaytadan bering. Noqulaylik uchun uzr!"
)
