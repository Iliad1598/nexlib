<div align="center">

# 📚 NexLib

**A local-first AI assistant for your PDF library — ask questions, get answers from your own books.**

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](./LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)](#requirements)
[![Privacy](https://img.shields.io/badge/Privacy-100%25_local-success.svg)](#-why-local)

*Developed by **Majid Mousavian Nezhadsadeghi***

</div>

---

NexLib is a lightweight desktop application that turns a folder of PDF books into a searchable, question-answering knowledge base. It reads every book you point it at, breaks the text into chunks, stores semantic embeddings in a local vector database, and then lets you chat with your library in natural language — every answer is grounded in the actual pages of your books, with book names and page numbers shown as sources.

Everything runs on your own machine. The text extraction, the semantic index, the search and the answer generation all happen locally through [Ollama](https://ollama.com); no book content ever leaves your computer. The user interface is bilingual (English / فارسی) and can be switched at runtime from the top bar.

## ✨ Features

- **Ask your library** — natural-language questions answered from the indexed books, with citations (book name + page number) you can toggle on or off.
- **Three answer modes** — *Books only* (strictly grounded in your library), *Model* (general knowledge of the local LLM), or *Both* (combined).
- **Local & private** — 100% offline indexing, search and generation via Ollama. No cloud, no API keys, no telemetry.
- **Multi-chat sidebar** — keep several conversations, each with its own saved history; history survives restarts.
- **Chat attachments** — attach extra PDF/TXT files to a chat and their content is indexed and cited too.
- **Optional online context** — one checkbox adds real-time CVE / MITRE lookups to the answer context (useful for security books).
- **Smart indexing** — batched embedding with worker threads, per-book progress, preflight checks, and stop/resume-friendly operation; interrupted writes are cleaned up automatically.
- **Live model status indicator** — a dot in the title bar shows whether the Ollama server and the embedding model are reachable, and re-checks itself every minute.
- **Bilingual UI** — English and Persian (Farsi) everywhere, switchable at any time; RTL-friendly fonts.
- **Safety nets** — atomic settings writes, friendly startup errors for missing drives, database inspection and recovery utilities.

## ⚙️ How it works

```mermaid
flowchart LR
    A["PDF library folder"] --> B["Text extraction<br/>(PyMuPDF)"]
    B --> C["Chunking"]
    C --> D["Embeddings<br/>(nomic-embed-text via Ollama)"]
    D --> E[("ChromaDB<br/>(local vector store)")]
    F["Your question"] --> G["Semantic search"]
    E --> G
    G --> H["Context + question →<br/>local LLM via Ollama"]
    H --> I["Answer + sources<br/>(book, page)"]
```

1. **Indexing** — every PDF in the library folder is scanned, its text extracted, split into overlapping chunks, embedded and stored in a persistent local ChromaDB collection.
2. **Asking** — your question is embedded with the same embedding model, the most similar chunks are retrieved, and the chat model answers using only that context (in *Books only* mode).
3. **Answering** — the answer is rendered in the chat, optionally with source references, attachments and online context mixed in.

## 📋 Requirements

| Requirement | Details |
|---|---|
| Operating system | Windows, Linux or macOS |
| Python | 3.10 or newer |
| [Ollama](https://ollama.com) | Installed and running locally (`ollama serve`) |
| Embedding model | **`nomic-embed-text`** — required, must be pulled once (see below) |
| Chat model | **Any** Ollama chat model that fits your hardware (you choose — see below) |
| Disk space | Enough for the vector index of your library (a few MB per hundred pages) |

## 🚀 Installation

### 1 — Get the code

```bash
git clone https://github.com/Iliad1598/nexlib.git
cd nexlib
```

### 2 — Install Ollama

Download and install Ollama from <https://ollama.com/download>, then make sure the server is running (on Windows/macOS it starts automatically; on Linux run `ollama serve`).

### 3 — Pull the required embedding model

NexLib uses **`nomic-embed-text`** for all indexing and semantic search. It is a small, fast model and it **must** be installed:

```bash
ollama pull nomic-embed-text
```

### 4 — Choose a chat model that fits your hardware

NexLib does **not** force a specific chat model — pick one from the [Ollama library](https://ollama.com/library) that matches your machine, pull it, and enter its exact name in **Settings → LLM Model**:

```bash
ollama pull <model-name-of-your-choice>
```

| Your hardware | Recommended size | What to expect |
|---|---|---|
| ~8 GB RAM, CPU only | Small (≈ 1–2 B parameters) | Fast, shorter answers |
| 16 GB RAM, CPU only | Medium (≈ 3–7 B) | Good balance of quality and speed |
| 16 GB+ RAM, or a GPU with ≥ 8 GB VRAM | Larger (≈ 7–14 B or more) | Best quality; GPU makes answers dramatically faster |

> 💡 Tips: quantized variants run faster; a GPU gives the biggest speed-up; the app keeps the model warm in memory for an hour between questions, so back-to-back questions are much faster than the first one.

### 5 — Install Python dependencies

```bash
python -m pip install -r requirements.txt
```

### 6 — (Optional) Create your settings file

The app works without one (defaults are used, and the file is created after the first run), but you can start from the shipped example:

```bash
cp settings.example.json settings.json   # Windows: copy settings.example.json settings.json
```

Then edit `settings.json` — `llm_model` is intentionally empty in the example; put the model name you pulled in step 4 there, or leave it empty and set it later in the Settings tab.

### 7 — Run

```bash
python main.py
```

## 🧭 First run

1. Open the **Settings** tab: choose your **library path** (the folder containing your PDFs), set the **LLM Model** to the chat model you pulled, keep the embedding model as `nomic-embed-text`, adjust the Ollama URL if the server is not on `localhost:11434`, and press **Save**.
2. Open the **Manage Books** tab and start **indexing**. NexLib first runs preflight checks (server reachable? embedding model installed?), then shows per-book progress. You can stop indexing at any time.
3. Go to the **Q&A** tab, pick an answer mode, and ask your first question.

## 🔧 Settings reference

| Setting | Meaning | Default |
|---|---|---|
| Library path | Folder containing your PDF books (with folder picker) | `~/Books` |
| Language | UI language: `fa` / `en` | `fa` |
| LLM Model | Name of your chosen Ollama chat model — **empty by design**, you fill it in | *(empty)* |
| Embedding model | Must be `nomic-embed-text` (required) | `nomic-embed-text` |
| Ollama URL | Base URL of the Ollama server | `http://localhost:11434` |
| CPU threads | Threads for LLM generation | 8 |
| Embed workers | Parallel workers used while indexing | 4 |
| Chunk size / overlap | Text chunking granularity (characters) | 500 / 50 |
| Top K | How many chunks are retrieved per question | 5 |

## 💬 Answer modes

| Mode | Behaviour |
|---|---|
| **Books only** | Answers are generated strictly from the indexed books; nothing is invented from general knowledge. |
| **Model** | The local LLM answers from its general knowledge (books are not consulted). |
| **Both** | Book context and model knowledge are combined. |

## 🛠 Troubleshooting

| Symptom | Fix |
|---|---|
| Status dot: *server unreachable* | Start Ollama (`ollama serve`) and check the URL in Settings. |
| Status dot: *embedding model missing* | Run `ollama pull nomic-embed-text`. |
| *"No chat model is configured yet"* | Enter a pulled chat model name in Settings → LLM Model. |
| Answers are slow | Use a smaller chat model, enable GPU acceleration if available, or lower the requested answer length. First question after a long pause re-loads the model. |
| Indexing fails halfway | Check the log in `logs/`; the preflight message names the exact cause (disk, server, model). |
| Library path moved / drive missing | Point Settings to the new folder, save, and restart the app. |
| Database looks corrupted | Run `python recover_data.py` (see Utilities). |

## 🧰 Utilities

| Script | Purpose |
|---|---|
| `python check_db.py` | Inspect the vector database: book count, chunk count, sample entries. |
| `python recover_data.py` | Diagnose and rebuild/repair a damaged RAG data folder. |
| `python core/test_ollama.py` | Quick connectivity test for the Ollama server. |

## 📁 Project structure

```
nexlib/
├── main.py                  # Application entry point
├── config.py                # Settings: load, validate, persist
├── i18n.py                  # All FA/EN UI strings
├── requirements.txt         # Python dependencies
├── settings.example.json    # Example settings (copy to settings.json)
├── check_db.py              # Vector database inspector
├── recover_data.py          # Database recovery tool
├── core/
│   ├── pdf_scanner.py       # Finds and categorizes PDFs in the library
│   ├── extractor.py         # PDF → text (PyMuPDF)
│   ├── chunker.py           # Text splitting
│   ├── vector_store.py      # ChromaDB + Ollama embeddings (batched)
│   ├── indexer.py           # Indexing pipeline with progress/stop
│   ├── retriever.py         # Semantic search over the index
│   ├── llm.py               # Answer generation (Ollama chat)
│   ├── chat_manager.py      # Multi-chat history persistence
│   ├── attachment_handler.py# Chat attachments → context
│   ├── web_search.py        # Optional online CVE/MITRE context
│   ├── db_sync.py           # Cleanup of interrupted temp writes
│   ├── logging_setup.py     # Log configuration
│   └── test_ollama.py       # Connectivity test
└── gui/
    ├── app.py               # Main window + model status indicator
    ├── tab_qa.py            # Q&A / chat tab
    ├── tab_manage.py        # Manage Books / indexing tab
    └── tab_settings.py      # Settings tab
```

## 🤝 Contributing

Issues and pull requests are welcome. Please keep the code style consistent (type hints, docstrings) and remember that both `fa` and `en` strings live in `i18n.py`.

## 📄 License

This project is licensed under the [Apache License 2.0](./LICENSE).
Copyright © 2026 **Majid Mousavian Nezhadsadeghi**.

---

<div align="center">

# 📚 NexLib — نسخه فارسی

**دستیار هوشمند محلی برای کتابخانه PDF شما — بپرسید، از کتاب‌های خودتان پاسخ بگیرید.**

*توسعه‌دهنده: **مجید موسویان نژادصادقی***

</div>

---

## 🇮🇷 معرفی

NexLib یک برنامه دسکتاپ سبک است که یک پوشه از کتاب‌های PDF را به یک پایگاه دانش پرسش‌وپاسخ‌محور تبدیل می‌کند. برنامه متن هر کتاب را استخراج می‌کند، آن را به قطعه‌های کوچک تقسیم می‌کند، بردارهای معنایی را در یک پایگاه‌داده برداری **کاملاً محلی** ذخیره می‌کند و سپس به شما اجازه می‌دهد با کتابخانه خود به زبان طبیعی گفت‌وگو کنید. هر پاسخ بر اساس متن واقعی کتاب‌ها ساخته می‌شود و نام کتاب و شماره صفحه به‌عنوان منبع نمایش داده می‌شود.

همه‌چیز روی سیستم خودتان اجرا می‌شود: استخراج متن، ایندکس معنایی، جستجو و تولید پاسخ همگی از طریق [Ollama](https://ollama.com) به‌صورت آفلاین انجام می‌شوند؛ هیچ محتوایی از کتاب‌های شما از سیستم خارج نمی‌شود. رابط کاربری دوزبانه (فارسی/انگلیسی) است و هر لحظه از نوار بالای برنامه قابل تغییر است.

## ✨ قابلیت‌ها

- **پرسش از کتابخانه** — پاسخ به سؤال‌های زبان طبیعی از میان کتاب‌های ایندکس‌شده، با ارجاع دقیق (نام کتاب + شماره صفحه) که می‌توانید نمایش آن را روشن/خاموش کنید.
- **سه حالت پاسخ‌دهی** — *فقط کتاب‌ها* (پاسخ صرفاً از کتابخانه شما)، *مدل* (دانش عمومی مدل زبانی)، *هر دو* (ترکیبی).
- **محلی و خصوصی** — ایندکس، جستجو و تولید پاسخ ۱۰۰٪ آفلاین با Ollama؛ بدون کلاد، بدون کلید API، بدون تله‌متری.
- **چت‌های چندگانه** — چند گفت‌وگوی جداگانه با تاریخچه ذخیره‌شده که پس از بستن برنامه هم باقی می‌ماند.
- **پیوست در گفت‌وگو** — می‌توانید فایل PDF/TXT به گفت‌وگو اضافه کنید تا محتوای آن نیز ایندکس و ارجاع شود.
- **زمینه آنلاین اختیاری** — با یک تیک، نتایج زنده CVE و MITRE به زمینه پاسخ اضافه می‌شود (مناسب کتاب‌های امنیتی).
- **ایندکس هوشمند** — امبدینگ دسته‌ای با چند کارگر موازی، پیشرفت به‌تفکیک کتاب، بررسی‌های پیش از شروع، و امکان توقف در هر لحظه؛ نوشته‌های ناتمام به‌صورت خودکار پاک‌سازی می‌شوند.
- **نشانگر وضعیت مدل** — یک نقطه رنگی در نوار بالا نشان می‌دهد سرور Ollama و مدل بردارساز در دسترس هستند یا نه، و هر دقیقه خودش را تازه می‌کند.
- **رابط دوزبانه** — فارسی و انگلیسی در تمام بخش‌ها، با فونت مناسب راست‌به‌چپ.
- **ایمنی داده‌ها** — ذخیره اتمی تنظیمات، پیام خطای دوستانه هنگام از‌دست‌رفتن درایو، ابزار بازرسی و بازیابی پایگاه‌داده.

## ⚙️ نحوه کار

1. **ایندکس‌گذاری** — همه PDFهای پوشه کتابخانه اسکن می‌شوند؛ متن استخراج، به قطعه‌های همپوشان تقسیم، امبد و در ChromaDB محلی ذخیره می‌شود.
2. **پرسش** — سؤال شما با همان مدل بردارساز به بردار تبدیل و شبیه‌ترین قطعه‌ها بازیابی می‌شوند.
3. **پاسخ** — مدل زبانیِ محلی، پاسخ را فقط بر اساس آن زمینه می‌نویسد و منابع نمایش داده می‌شوند.

## 📋 پیش‌نیازها

| پیش‌نیاز | توضیح |
|---|---|
| سیستم‌عامل | ویندوز، لینوکس یا مک |
| Python | نسخه 3.10 یا جدیدتر |
| [Ollama](https://ollama.com) | نصب‌شده و در حال اجرا (`ollama serve`) |
| مدل بردارساز | **`nomic-embed-text`** — الزامی و باید یک بار دانلود شود |
| مدل چت | **هر مدل** گفت‌وگویی از کتابخانه Ollama که به سخت‌افزار شما بخورد — انتخاب با شماست |
| فضا | فضای کافی برای ایندکس برداری کتاب‌ها |

## 🚀 نصب

**۱ — دریافت کد:**

```bash
git clone https://github.com/Iliad1598/nexlib.git
cd nexlib
```

**۲ — نصب Ollama:** از <https://ollama.com/download> دانلود و نصب کنید و مطمئن شوید سرور در حال اجراست (در ویندوز و مک خودکار است؛ در لینوکس `ollama serve`).

**۳ — دانلود مدل بردارسازِ الزامی:**

```bash
ollama pull nomic-embed-text
```

**۴ — انتخاب مدل چت متناسب با سخت‌افزار خود:**

NexLib هیچ مدل چت خاصی را تحمیل نمی‌کند. از [کتابخانه Ollama](https://ollama.com/library) مدلی متناسب با سیستم خود انتخاب کنید، دانلود کنید و **نام دقیق** آن را در **تنظیمات → LLM Model** وارد کنید:

```bash
ollama pull <نام-مدل-انتخابی-شما>
```

| سخت‌افزار شما | اندازه پیشنهادی | انتظار |
|---|---|---|
| حدود ۸ گیگ رم، فقط CPU | کوچک (≈ ۱ تا ۲ میلیارد پارامتر) | سریع، پاسخ‌های کوتاه‌تر |
| ۱۶ گیگ رم، فقط CPU | متوسط (≈ ۳ تا ۷ میلیارد پارامتر) | تعادل کیفیت و سرعت |
| ۱۶ گیگ رم به بالا، یا GPU با حداقل ۸ گیگ حافظه | بزرگ‌تر (≈ ۷ تا ۱۴ میلیارد پارامتر یا بیشتر) | بهترین کیفیت؛ GPU سرعت را چندین برابر می‌کند |

> 💡 نکته: نسخه‌های کوانتیزه سریع‌ترند؛ GPU بیشترین سرعت را می‌دهد؛ برنامه مدل را تا یک ساعت در حافظه نگه می‌دارد، پس سؤال‌های پشت‌سرهم بسیار سریع‌تر از سؤال اول‌اند.

**۵ — نصب پیش‌نیازهای پایتون:**

```bash
python -m pip install -r requirements.txt
```

**۶ — (اختیاری) ساخت فایل تنظیمات:** برنامه بدون آن هم کار می‌کند (پیش‌فرض‌ها اعمال و پس از اولین اجرا فایل ساخته می‌شود)، اما می‌توانید از نمونه شروع کنید:

```bash
cp settings.example.json settings.json
```

سپس فایل را ویرایش کنید — مقدار `llm_model` در نمونه عمداً خالی است؛ نام مدلی که در مرحله ۴ دانلود کردید را در آن بگذارید یا بعداً از تب تنظیمات وارد کنید.

**۷ — اجرا:**

```bash
python main.py
```

## 🧭 راه‌اندازی اول

1. در تب **تنظیمات**: مسیر کتابخانه (پوشه PDFها) را انتخاب کنید، در **LLM Model** نام مدل چت خود را بنویسید، مدل بردارساز را روی `nomic-embed-text` نگه دارید، در صورت نیاز نشانی سرور Ollama را اصلاح کنید و **ذخیره** بزنید.
2. در تب **مدیریت کتاب‌ها** ایندکس را شروع کنید. ابتدا بررسی‌های پیش‌از‌شروع انجام می‌شود (سرور در دسترس است؟ مدل بردارساز نصب است؟) و سپس پیشرفت به‌تفکیک کتاب نمایش داده می‌شود؛ هر وقت خواستید می‌توانید متوقف کنید.
3. به تب **پرسش و پاسخ** بروید، حالت پاسخ را انتخاب کنید و اولین سؤال خود را بپرسید.

## 🔧 مرجع تنظیمات

| تنظیم | معنا | پیش‌فرض |
|---|---|---|
| مسیر کتابخانه | پوشه کتاب‌های PDF (با انتخابگر پوشه) | `~/Books` |
| زبان | زبان رابط: `fa` / `en` | `fa` |
| LLM Model | نام مدل چت انتخابی شما — **عمداً خالی است**، خودتان وارد کنید | *(خالی)* |
| مدل بردارساز | باید `nomic-embed-text` باشد (الزامی) | `nomic-embed-text` |
| نشانی Ollama | نشانی پایه سرور Ollama | `http://localhost:11434` |
| رشته‌های CPU | تعداد رشته‌ها برای تولید پاسخ | ۸ |
| کارگرهای امبد | کارگرهای موازی هنگام ایندکس | ۴ |
| اندازه/همپوشانی قطعه | درشت‌نمایی تقسیم متن (کاراکتر) | ۵۰۰ / ۵۰ |
| Top K | چند قطعه برای هر سؤال بازیابی شود | ۵ |

## 💬 حالت‌های پاسخ‌دهی

| حالت | رفتار |
|---|---|
| **فقط کتاب‌ها** | پاسخ فقط از کتاب‌های ایندکس‌شده ساخته می‌شود؛ هیچ چیز از دانش عمومی مدل اضافه نمی‌شود. |
| **مدل** | مدل زبانی محلی از دانش عمومی خودش پاسخ می‌دهد (کتاب‌ها بررسی نمی‌شوند). |
| **هر دو** | زمینه کتاب‌ها و دانش مدل ترکیب می‌شوند. |

## 🛠 رفع اشکال

| مشکل | راه‌حل |
|---|---|
| نقطه وضعیت: سرور در دسترس نیست | Ollama را اجرا کنید (`ollama serve`) و نشانی را در تنظیمات بررسی کنید. |
| نقطه وضعیت: مدل بردارساز نصب نیست | `ollama pull nomic-embed-text` را اجرا کنید. |
| پیام «هنوز مدل چتی تنظیم نشده است» | در تنظیمات، نام مدل چت دانلود‌شده را در LLM Model وارد کنید. |
| پاسخ‌ها کند است | مدل کوچک‌تر انتخاب کنید؛ در صورت وجود، GPU را فعال کنید؛ طول پاسخ را محدودتر کنید. سؤال اول پس از یک مکث طولانی به‌خاطر بارگذاری مجدد مدل کند است. |
| ایندکس نیمه‌کاره خطا داد | لاگ در پوشه `logs/` را ببینید؛ پیام بررسی پیش‌از‌شروع علت دقیق را می‌گوید. |
| مسیر کتابخانه جابه‌جا شده | در تنظیمات مسیر جدید را انتخاب، ذخیره و برنامه را یک بار بازکردن ببندید و باز کنید. |
| پایگاه‌داده به‌هم‌ریخته است | `python recover_data.py` را اجرا کنید (بخش ابزارها). |

## 🧰 ابزارهای جانبی

| اسکریپت | کار |
|---|---|
| `python check_db.py` | بازرسی پایگاه برداری: تعداد کتاب، تعداد قطعه، نمونه رکوردها. |
| `python recover_data.py` | تشخیص و ترمیم/بازسازی پوشه داده آسیب‌دیده. |
| `python core/test_ollama.py` | تست سریع اتصال به سرور Ollama. |

## 📄 مجوز

این پروژه تحت [مجوز Apache نسخه 2.0](./LICENSE) منتشر می‌شود.
حق نشر © ۲۰۲۶ — **مجید موسویان نژادصادقی**
