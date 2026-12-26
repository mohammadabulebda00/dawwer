"""Interface text in English and Arabic."""

from __future__ import annotations

import ctypes
import locale
import sys

STRINGS = {
    "en": {
        "app": "Dawwer",
        "tagline": "Search inside your files. Offline, in Arabic and English.",
        "placeholder": "Search inside your files…",
        "folders": "Folders",
        "language": "العربية",
        "all": "All", "pdf": "PDF", "word": "Word", "excel": "Excel", "slides": "Slides",
        "text": "Text", "image": "Images",
        "ready": "{files} files ready to search",
        "updating": "Reading files: {done} of {found}",
        "finding": "Looking for files: {found} found",
        "ocr_progress": "{files} files searchable. Reading images and scans: {done} of {total}",
        "updated": "Up to date. {files} files ready to search.",
        "results": "{count} files",
        "results_more": "First {count} files",
        "open": "Open", "show": "Show in folder", "copy": "Copy path", "copied": "Path copied",
        "no_results": "No file contains “{query}”",
        "no_results_body": "Check the spelling, try fewer words, or add the folder that has the file.",
        "start_title": "Find any file by what's written inside it",
        "start_body": "Choose the folders to search. Dawwer reads Word, Excel, PowerPoint, PDF and text files, and the text in images and scanned papers. Everything stays on this computer.",
        "start_button": "Start",
        "start_ocr": "Read text in images and scanned PDFs (slower, uses Windows OCR)",
        "empty_title": "Type to search",
        "empty_body": "Words in any order. Arabic spelling differences are ignored: أ إ آ ا, ة ه, ى ي and diacritics.\nDouble-click a result or press Enter to open it.",
        "folders_title": "Folders to search",
        "add": "Add folder…", "remove": "Remove",
        "ocr": "Read text in images and scanned PDFs (OCR)",
        "ocr_missing": "Windows OCR isn't available on this computer, so images are skipped.",
        "rebuild": "Rebuild index", "clear_index": "Delete index",
        "clear_confirm": "Delete the search index? Your files are not touched. Dawwer will read them again.",
        "index_at": "The index is stored only on this computer:\n{path}",
        "done": "Done",
        "suggest_documents": "Documents", "suggest_desktop": "Desktop", "suggest_downloads": "Downloads",
        "suggest_onedrive": "OneDrive",
        "place_page": "page {n}", "place_slide": "slide {n}", "place_sheet": "sheet {n}",
        "name_match": "Name matches",
        "newest": "Newest first", "refresh": "Refresh",
        "also_on": "Also on: {places}",
        "open_failed": "Couldn't open this file. It may have been moved or deleted.",
        "drop_added": "Folder added",
    },
    "ar": {
        "app": "دوّر",
        "tagline": "دوّر جوّا ملفاتك. بدون إنترنت، بالعربي والإنجليزي.",
        "placeholder": "دوّر جوّا ملفاتك…",
        "folders": "المجلدات",
        "language": "English",
        "all": "الكل", "pdf": "PDF", "word": "Word", "excel": "Excel", "slides": "عروض",
        "text": "نصوص", "image": "صور",
        "ready": "{files} ملف جاهز للبحث",
        "updating": "عم بقرأ الملفات: {done} من {found}",
        "finding": "عم بدوّر على الملفات: لقيت {found}",
        "ocr_progress": "{files} ملف جاهز للبحث. عم بقرأ الصور والأوراق الممسوحة: {done} من {total}",
        "updated": "كلشي محدّث. {files} ملف جاهز للبحث.",
        "results": "{count} ملف",
        "results_more": "أول {count} ملف",
        "open": "فتح", "show": "عرض بالمجلد", "copy": "نسخ المسار", "copied": "انتسخ المسار",
        "no_results": "ما في ملف فيه «{query}»",
        "no_results_body": "تأكد من الكتابة، جرّب كلمات أقل، أو ضيف المجلد اللي فيه الملف.",
        "start_title": "لاقي أي ملف من الكلام اللي جوّاه",
        "start_body": "اختار المجلدات اللي بدك تدوّر فيها. دوّر بيقرأ ملفات Word وExcel وPowerPoint وPDF والنصوص، وكمان الكلام اللي بالصور والأوراق الممسوحة. كلشي بيضل على جهازك.",
        "start_button": "يلا نبلّش",
        "start_ocr": "اقرأ الكلام بالصور وملفات PDF الممسوحة (أبطأ، بيستخدم OCR تبع ويندوز)",
        "empty_title": "اكتب لتدوّر",
        "empty_body": "الكلمات بأي ترتيب. فروقات الكتابة بالعربي ما بتأثر: أ إ آ ا، ة ه، ى ي والتشكيل.\nدبل كليك على النتيجة أو Enter لفتحها.",
        "folders_title": "مجلدات البحث",
        "add": "إضافة مجلد…", "remove": "إزالة",
        "ocr": "اقرأ الكلام بالصور وملفات PDF الممسوحة (OCR)",
        "ocr_missing": "OCR تبع ويندوز مش متوفر على هالجهاز، فالصور ما رح تنقرأ.",
        "rebuild": "إعادة بناء الفهرس", "clear_index": "حذف الفهرس",
        "clear_confirm": "تحذف فهرس البحث؟ ملفاتك ما بتتأثر، ودوّر رح يقرأها من جديد.",
        "index_at": "الفهرس محفوظ على جهازك بس:\n{path}",
        "done": "تم",
        "suggest_documents": "المستندات", "suggest_desktop": "سطح المكتب", "suggest_downloads": "التنزيلات",
        "suggest_onedrive": "OneDrive",
        "place_page": "صفحة {n}", "place_slide": "شريحة {n}", "place_sheet": "ورقة {n}",
        "name_match": "الاسم مطابق",
        "newest": "الأحدث أولًا", "refresh": "تحديث الملفات",
        "also_on": "موجود كمان: {places}",
        "open_failed": "ما قدرت أفتح الملف. يمكن انّقل أو انحذف.",
        "drop_added": "انضاف المجلد",
    },
}


def system_language() -> str:
    code = ""
    if sys.platform == "win32":
        try:
            code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        except (AttributeError, OSError):
            code = ""
    code = code or (locale.getlocale()[0] or "")
    return "ar" if code.lower().startswith("ar") else "en"


class Text:
    def __init__(self, language: str | None = None):
        self.language = language if language in STRINGS else system_language()

    @property
    def rtl(self) -> bool:
        return self.language == "ar"

    def __call__(self, key: str, **values) -> str:
        text = STRINGS[self.language].get(key, STRINGS["en"].get(key, key))
        return text.format(**values) if values else text

    def place(self, place: str) -> str:
        if not place:
            return ""
        word, _, rest = place.partition(" ")
        if word in ("page", "slide", "sheet"):
            return self(f"place_{word}", n=rest)
        return place
