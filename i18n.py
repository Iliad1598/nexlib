# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — i18n.py
#  Bilingual string catalog (fa / en) with correct Persian shaping for
#  Tkinter, plus a graceful fallback when the reshaper stack is missing.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Bilingual UI strings and Persian text shaping for Tkinter."""

from __future__ import annotations

import logging

try:  # Optional visual-dependency stack; degrade gracefully when absent.
    import arabic_reshaper
    from bidi.algorithm import get_display

    BIDI_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the environment
    BIDI_AVAILABLE = False

logger = logging.getLogger(__name__)

STRINGS: dict[str, dict[str, str]] = {
    "fa": {
        "app_title": "NexLib",
        "tab_qa": "پرسش و پاسخ",
        "tab_manage": "مدیریت کتاب‌ها",
        "tab_settings": "تنظیمات",
        "lang_short": "زبان:",

        "question_label": "پرسش شما:",
        "ask_button": "بپرس",
        "answer_label": "پاسخ:",
        "sources_label": "منابع:",
        "source_line": "📖 {} — صفحه {}",
        "show_sources": "نمایش منبع کتاب‌ها",
        "mode_label": "منبع پاسخ:",
        "mode_books": "فقط کتاب‌ها",
        "mode_model": "فقط دانش مدل",
        "mode_both": "هر دو (ترکیبی)",
        "books_filter": "کتاب‌های مورد جستجو:",
        "select_all": "انتخاب همه",
        "clear_all": "پاک کردن همه",

        "library_path_label": "مسیر کتابخانه:",
        "change_button": "تغییر",
        "select_folder_title": "انتخاب پوشه کتابخانه",
        "refresh_button": "بروزرسانی لیست",
        "add_book": "+ افزودن کتاب",
        "remove_book": "حذف از سیستم",
        "col_name": "نام کتاب",
        "col_category": "دسته",
        "col_size": "حجم",
        "col_status": "وضعیت",
        "filter_category": "فیلتر دسته:",
        "all_categories": "همه",

        # Index statuses
        "status_not_indexed": "ایندکس نشده",
        "status_indexed": "ایندکس شده",
        "status_no_text": "نیاز به OCR",

        # Manage tab workflow
        "index_selected": "ایندکس کتاب‌های انتخاب‌شده",
        "selected_count": "انتخاب شده: {}",
        "stats_summary": "کل: {total}  |  ایندکس شده: {indexed}  |  ایندکس نشده: {pending}  |  نیاز به OCR: {ocr}",
        "scan_summary": "{} کتاب در {} دسته پیدا شد",
        "no_library": "مسیر کتابخانه تنظیم نشده است",
        "scanning": "در حال اسکن و همگام‌سازی دیتابیس... لطفاً صبر کنید.",
        "scan_error": "خطا در اسکن: {}",
        "processing_book": "در حال پردازش: {}...",
        "processed_progress": "پردازش {} کتاب انجام شد. آخرین کتاب {} قطعه داشت.",
        "processed_progress_err": "پردازش {} کتاب انجام شد. (خطا در آخرین مورد)",
        "please_select_books": "لطفاً ابتدا کتاب‌های موردنظر را انتخاب کنید.",
        "info_title": "اطلاع",
        "indexing_errors": "خطاهای ایندکس",
        "indexing_failed_list": "کتاب‌های زیر ایندکس نشدند:\n\n",
        "and_more": "...و {} مورد دیگر.",
        "finished_with_errors": "پایان کار با {} خطا.",
        "indexing_success": "ایندکس با موفقیت انجام شد.",

        # Q&A / chat workflow
        "new_chat": "+ چت جدید",
        "delete_chat": "حذف چت",
        "delete_confirm_title": "حذف",
        "delete_chat_confirm": "این چت حذف شود؟",
        "chat_you": "👤 شما:",
        "chat_ai": "🤖 هوش مصنوعی:",
        "thinking": "در حال فکر کردن...",
        "error_status": "خطا",
        "error_title": "خطا",
        "system_error": "خطای سیستم: {}",
        "db_still_loading": "دیتابیس هنوز در حال بارگذاری است. چند لحظه بعد دوباره تلاش کنید.",
        "save_answer": "ذخیره پاسخ",
        "saved_title": "ذخیره شد",
        "answer_saved": "پاسخ با موفقیت ذخیره شد.",
        "save_failed": "خطا در ذخیره‌سازی: {}",

        # Attachments & web search
        "attachments_label": "پیوست‌ها",
        "select_files_title": "انتخاب فایل‌ها",
        "add_file": "افزودن فایل",
        "remove_btn": "حذف",
        "remove_file_confirm": "{} حذف شود؟",
        "removing": "در حال حذف...",
        "removed": "حذف شد.",
        "remove_failed": "حذف ناموفق بود.",
        "processing_attachments": "در حال پردازش پیوست‌ها...",
        "attach_failed": "ناموفق: {}",
        "web_search_toggle": "🌐 جستجوی وب (CVE/MITRE)",

        # Settings tab
        "language_label": "زبان رابط:",
        "llm_model_label": "مدل زبانی:",
        "embedding_model_label": "مدل بردارساز:",
        "ollama_url_label": "آدرس Ollama:",
        "cpu_threads_label": "ترد پردازنده (مدل زبانی):",
        "embed_workers_label": "تعداد کارگران بردارساز:",
        "save_button": "ذخیره",
        "saved_message": "تنظیمات ذخیره شد",
        "restart_hint": "برای اعمال کامل، برنامه را دوباره اجرا کنید",
        "startup_error_title": "خطای راه‌اندازی",
        "bad_library_path_msg": (
            "دسترسی به مسیر کتابخانه ممکن نشد:\n{path}\n\n"
            "مسیر را در فایل settings.json اصلاح کنید یا پوشه را بسازید, "
            "سپس برنامه را دوباره اجرا کنید.\n\nجزئیات فنی:\n{err}"
        ),

        # Model status indicator & indexing preflight
        "status_checking": "وضعیت مدل: در حال بررسی…",
        "status_connected": "مدل متصل است",
        "status_disconnected": "مدل قطع است",
        "status_model_missing": "مدل بردارساز نصب نیست",
        "preflight_title": "عدم دسترسی به سرور Ollama",
        "preflight_server_down": (
            "سرور Ollama در دسترس نیست: {url}\n\n"
            "۱) برنامه Ollama را اجرا کنید (در خط فرمان: ollama serve).\n"
            "۲) مدل بردارساز را نصب کنید:  ollama pull {model}\n"
            "۳) سپس دوباره روی «ایندکس» کلیک کنید."
        ),
        "preflight_model_missing": (
            "مدل بردارساز «{model}» روی سرور Ollama نصب نیست.\n\n"
            "در خط فرمان اجرا کنید:\n  ollama pull {model}\n\n"
            "مدل‌های نصب‌شده روی سرور: {available}"
        ),
        "indexing_aborted_server": "ایندکس متوقف شد: سرور بردارساز پاسخ نمی‌دهد.",
        "embedding_progress": "بردارسازی {done}/{total} قطعه — {book}",
        "ask_server_down": (
            "سرور Ollama در دسترس نیست. ابتدا برنامه Ollama را اجرا کنید "
            "(ollama serve) و مدل‌ها را نصب کنید، سپس دوباره تلاش کنید."
        ),
    },
    "en": {
        "app_title": "NexLib",
        "tab_qa": "Q&A",
        "tab_manage": "Manage Books",
        "tab_settings": "Settings",
        "lang_short": "Lang:",

        "question_label": "Your question:",
        "ask_button": "Ask",
        "answer_label": "Answer:",
        "sources_label": "Sources:",
        "source_line": "📖 {} - Page {}",
        "show_sources": "Show book references",
        "mode_label": "Answer source:",
        "mode_books": "Books only",
        "mode_model": "Model knowledge only",
        "mode_both": "Both (combined)",
        "books_filter": "Search in books:",
        "select_all": "Select all",
        "clear_all": "Clear all",

        "library_path_label": "Library path:",
        "change_button": "Change",
        "select_folder_title": "Choose library folder",
        "refresh_button": "Refresh list",
        "add_book": "+ Add book",
        "remove_book": "Remove from system",
        "col_name": "Book name",
        "col_category": "Category",
        "col_size": "Size",
        "col_status": "Status",
        "filter_category": "Category filter:",
        "all_categories": "All",

        # Index statuses
        "status_not_indexed": "Not indexed",
        "status_indexed": "Indexed",
        "status_no_text": "Needs OCR",

        # Manage tab workflow
        "index_selected": "Index Selected Books",
        "selected_count": "Selected: {}",
        "stats_summary": "Total: {total}  |  Indexed: {indexed}  |  Not Indexed: {pending}  |  Needs OCR: {ocr}",
        "scan_summary": "Found {} books in {} categories",
        "no_library": "Library path not set",
        "scanning": "Scanning & syncing DB... Please wait.",
        "scan_error": "Scan error: {}",
        "processing_book": "Processing: {}...",
        "processed_progress": "Processed {} books. Last had {} chunks.",
        "processed_progress_err": "Processed {} books. (Error on last one)",
        "please_select_books": "Please select books to index.",
        "info_title": "Info",
        "indexing_errors": "Indexing Errors",
        "indexing_failed_list": "The following books failed to index:\n\n",
        "and_more": "...and {} more.",
        "finished_with_errors": "Finished with {} errors.",
        "indexing_success": "Indexing completed successfully.",

        # Q&A / chat workflow
        "new_chat": "+ New Chat",
        "delete_chat": "Delete Chat",
        "delete_confirm_title": "Delete",
        "delete_chat_confirm": "Delete this chat?",
        "chat_you": "👤 You:",
        "chat_ai": "🤖 AI:",
        "thinking": "Thinking...",
        "error_status": "Error",
        "error_title": "Error",
        "system_error": "System Error: {}",
        "db_still_loading": "Database is still loading. Please wait a few seconds and try again.",
        "save_answer": "Save Answer",
        "saved_title": "Saved",
        "answer_saved": "Answer saved successfully.",
        "save_failed": "Failed to save: {}",

        # Attachments & web search
        "attachments_label": "Attachments",
        "select_files_title": "Select Files",
        "add_file": "Add File",
        "remove_btn": "Remove",
        "remove_file_confirm": "Remove {}?",
        "removing": "Removing...",
        "removed": "Removed.",
        "remove_failed": "Failed to remove.",
        "processing_attachments": "Processing attachments...",
        "attach_failed": "Failed: {}",
        "web_search_toggle": "🌐 Web Search (CVE/MITRE)",

        # Settings tab
        "language_label": "UI language:",
        "llm_model_label": "LLM model:",
        "embedding_model_label": "Embedding model:",
        "ollama_url_label": "Ollama URL:",
        "cpu_threads_label": "CPU Threads (LLM):",
        "embed_workers_label": "Embed Workers:",
        "save_button": "Save",
        "saved_message": "Settings saved",
        "restart_hint": "Restart the app to fully apply",
        "startup_error_title": "Startup error",
        "bad_library_path_msg": (
            "The library path is not accessible:\n{path}\n\n"
            "Fix it in settings.json or create the folder, "
            "then start the app again.\n\nDetails:\n{err}"
        ),

        # Model status indicator & indexing preflight
        "status_checking": "Model status: checking…",
        "status_connected": "Model connected",
        "status_disconnected": "Model disconnected",
        "status_model_missing": "Embedding model missing",
        "preflight_title": "Ollama server unreachable",
        "preflight_server_down": (
            "The Ollama server is not reachable at: {url}\n\n"
            "1) Start Ollama (in a terminal: ollama serve).\n"
            "2) Install the embedding model:  ollama pull {model}\n"
            "3) Then click 'Index' again."
        ),
        "preflight_model_missing": (
            "The embedding model '{model}' is not installed on the Ollama server.\n\n"
            "Run in a terminal:\n  ollama pull {model}\n\n"
            "Models installed on the server: {available}"
        ),
        "indexing_aborted_server": "Indexing stopped: the embedding server is not responding.",
        "embedding_progress": "Embedding {done}/{total} chunks — {book}",
        "ask_server_down": (
            "The Ollama server is not reachable. Start Ollama first "
            "(ollama serve), install the models, then try again."
        ),
    },
}


def _shape(text: str) -> str:
    """Fix Persian text so it renders correctly inside Tkinter widgets."""
    if not text or not BIDI_AVAILABLE:
        return text
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


class I18n:
    """Tiny translation helper with per-language string catalogs."""

    def __init__(self, lang: str = "fa") -> None:
        self.lang = lang if lang in STRINGS else "fa"

    def set_lang(self, lang: str) -> None:
        """Switch the active UI language (ignored for unknown codes)."""
        if lang in STRINGS:
            self.lang = lang

    def t(self, key: str, *args, **kwargs) -> str:
        """Translate ``key`` in the active language and format it.

        Positional and keyword arguments are forwarded to ``str.format``.
        Missing keys fall back to English and then to the key itself, and
        formatting problems never raise into the caller.
        """
        text = STRINGS.get(self.lang, {}).get(key) or STRINGS["en"].get(key, key)
        if args or kwargs:
            try:
                text = text.format(*args, **kwargs)
            except (IndexError, KeyError, ValueError) as exc:
                logger.debug("i18n formatting issue for key '%s': %s", key, exc)
        if self.lang == "fa":
            return _shape(text)
        return text


#: Application-wide singleton used by every GUI component.
i18n = I18n()
