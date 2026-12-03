from __future__ import annotations

import re
from dataclasses import dataclass

LANG_NAMES = {
    "uz": "Uzbek (Latin script, modern Uzbek orthography)",
    "ru": "Russian",
    "en": "English",
}

LABELS: dict[str, dict[str, str]] = {
    "uz": {
        "ministry": "O‘ZBEKISTON RESPUBLIKASI OLIY TA’LIM, FAN VA INNOVATSIYALAR VAZIRLIGI",
        "referat": "REFERAT",
        "mustaqil": "MUSTAQIL ISH",
        "subject": "Fan",
        "topic": "Mavzu",
        "done_by": "Bajardi",
        "checked_by": "Tekshirdi",
        "plan": "REJA",
        "intro": "KIRISH",
        "conclusion": "XULOSA",
        "refs": "FOYDALANILGAN ADABIYOTLAR",
        "agenda": "Reja",
        "thanks": "E’tiboringiz uchun rahmat!",
        "author": "Muallif",
    },
    "ru": {
        "ministry": "МИНИСТЕРСТВО ВЫСШЕГО ОБРАЗОВАНИЯ, НАУКИ И ИННОВАЦИЙ РЕСПУБЛИКИ УЗБЕКИСТАН",
        "referat": "РЕФЕРАТ",
        "mustaqil": "САМОСТОЯТЕЛЬНАЯ РАБОТА",
        "subject": "Предмет",
        "topic": "Тема",
        "done_by": "Выполнил(а)",
        "checked_by": "Проверил(а)",
        "plan": "ПЛАН",
        "intro": "ВВЕДЕНИЕ",
        "conclusion": "ЗАКЛЮЧЕНИЕ",
        "refs": "СПИСОК ЛИТЕРАТУРЫ",
        "agenda": "План",
        "thanks": "Спасибо за внимание!",
        "author": "Автор",
    },
    "en": {
        "ministry": "MINISTRY OF HIGHER EDUCATION, SCIENCE AND INNOVATION OF THE REPUBLIC OF UZBEKISTAN",
        "referat": "ESSAY",
        "mustaqil": "INDEPENDENT STUDY",
        "subject": "Subject",
        "topic": "Topic",
        "done_by": "Prepared by",
        "checked_by": "Checked by",
        "plan": "OUTLINE",
        "intro": "INTRODUCTION",
        "conclusion": "CONCLUSION",
        "refs": "REFERENCES",
        "agenda": "Outline",
        "thanks": "Thank you for your attention!",
        "author": "Author",
    },
}

DOC_TITLES = {"referat": "referat", "mustaqil": "mustaqil_ish", "taqdimot": "taqdimot", "yozma": "yozma_ish"}


@dataclass
class TitleInfo:
    university: str = ""
    group: str = ""
    student: str = ""
    teacher: str = ""

    @classmethod
    def parse(cls, raw: str | None) -> TitleInfo:
        """Foydalanuvchi yuborgan 4 qatorli matnni (universitet, guruh, talaba, o‘qituvchi) ajratadi."""
        if not raw:
            return cls()
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if len(lines) == 1:
            # Hammasi bitta qatorda: «1) TATU 2) DI-21 3) Siroj 4) Aliyev» yoki «TATU, DI-21, Siroj, Aliyev»
            parts = [x.strip() for x in re.split(r"(?:^|\s)[1-4]\s*[).]\s*", lines[0]) if x.strip()]
            if len(parts) < 2:
                parts = [x.strip() for x in re.split(r"\s*[;|]\s*", lines[0]) if x.strip()]
            if len(parts) >= 2:
                lines = parts
        # «1) Universitet» kabi raqamlarni olib tashlaymiz
        lines = [re.sub(r"^[1-4]\s*[).]\s*", "", ln).strip() for ln in lines][:4]
        lines += [""] * (4 - len(lines))
        return cls(university=lines[0], group=lines[1], student=lines[2], teacher=lines[3])
