# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — gui/tab_qa.py
#  Q&A / chat tab: multi-chat sidebar, attachments, answer-source mode,
#  optional CVE/MITRE web context, Markdown-ish rendering with RTL support
#  and code highlighting via Pygments.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Q&A chat tab of the nexlib GUI."""

from __future__ import annotations

import re
import threading
from pathlib import Path

import pygments
import tkinter as tk
import arabic_reshaper
from bidi.algorithm import get_display
from pygments.lexers import get_lexer_by_name
from pygments.token import Token
from tkinter import filedialog, messagebox, ttk

from config import data_path
from core.attachment_handler import process_attachment, remove_attachment
from core.chat_manager import ChatManager
from core.llm import generate_response
from core.retriever import Retriever
from core.vector_store import EmbeddingError
from i18n import i18n

#: Matches fenced Markdown code blocks: ```lang\ncode```
_CODE_BLOCK_RE = re.compile(r"```(\w*)\n?([\s\S]*?)```")

#: Detects lines containing Arabic/Persian characters for RTL rendering.
_RTL_CHAR_RE = re.compile(r"[\u0600-\u06FF]")

#: Pygments token families mapped to VS Code dark theme colors.
_CODE_COLORS: tuple[tuple, ...] = (
    (Token.Keyword, "#569cd6"),
    (Token.Name.Function, "#dcdcaa"),
    (Token.Name.Class, "#4ec9b0"),
    (Token.Literal.String, "#ce9178"),
    (Token.Literal.Number, "#b5cea8"),
    (Token.Comment, "#6a9955"),
)
_CODE_DEFAULT_COLOR = "#d4d4d4"


class QATab(ttk.Frame):
    """Chat panel with side chats, attachments and rich answer rendering."""

    def __init__(self, parent, config: dict, on_lang_change=None):
        super().__init__(parent)
        self.config_data = config
        self.on_lang_change = on_lang_change
        self.is_thinking = False
        self.retriever = None

        data_dir = data_path(self.config_data)
        self.chat_mgr = ChatManager(data_dir)

        self.current_chat_id: str | None = None
        self.current_attachments: list[dict] = []
        self.chat_titles: list[str] = []

        self._build_widgets()
        self.rebuild_texts()
        self.refresh_chat_list()
        self._new_chat()

        # Load the vector store in the background so the UI never blocks.
        threading.Thread(target=self._init_retriever, args=(data_dir,), daemon=True).start()

    # ------------------------------------------------------------------ #
    #  Construction                                                       #
    # ------------------------------------------------------------------ #
    def _build_widgets(self) -> None:
        self.paned = ttk.PanedWindow(self, orient="horizontal")
        self.paned.pack(fill="both", expand=True, padx=4, pady=4)

        # ================= SIDEBAR =================
        self.sidebar = ttk.Frame(self.paned, width=200)
        self.paned.add(self.sidebar, weight=1)

        self.new_chat_btn = ttk.Button(self.sidebar, command=self._new_chat)
        self.new_chat_btn.pack(fill="x", padx=4, pady=4)
        self.del_chat_btn = ttk.Button(self.sidebar, command=self._delete_chat)
        self.del_chat_btn.pack(fill="x", padx=4, pady=(0, 4))

        self.chat_listbox = tk.Listbox(self.sidebar, exportselection=False)
        self.chat_listbox.pack(fill="both", expand=True, padx=4, pady=4)
        self.chat_listbox.bind("<<ListboxSelect>>", self._on_chat_select)

        # ================= CHAT AREA =================
        self.chat_area = ttk.Frame(self.paned)
        self.paned.add(self.chat_area, weight=4)

        # Top controls: answer source mode + toggles.
        self.top_frame = ttk.LabelFrame(self.chat_area)
        self.top_frame.pack(fill="x", padx=8, pady=4)

        self.mode_var = tk.StringVar(value=self.config_data.get("answer_mode", "both"))
        self.rb_books = ttk.Radiobutton(self.top_frame, value="books", variable=self.mode_var)
        self.rb_model = ttk.Radiobutton(self.top_frame, value="model", variable=self.mode_var)
        self.rb_both = ttk.Radiobutton(self.top_frame, value="both", variable=self.mode_var)
        self.rb_books.pack(side="right", padx=4)
        self.rb_model.pack(side="right", padx=4)
        self.rb_both.pack(side="right", padx=4)

        self.use_web_var = tk.BooleanVar(value=False)
        self.chk_web = ttk.Checkbutton(self.top_frame, variable=self.use_web_var)
        self.chk_web.pack(side="left", padx=6, pady=4)

        self.show_sources_var = tk.BooleanVar(value=self.config_data.get("show_sources_default", False))
        self.chk_sources = ttk.Checkbutton(self.top_frame, variable=self.show_sources_var)
        self.chk_sources.pack(side="left", padx=6, pady=4)

        # Attachments frame.
        self.att_frame = ttk.LabelFrame(self.chat_area)
        self.att_frame.pack(fill="x", padx=8, pady=4)
        self.att_listbox = tk.Listbox(self.att_frame, height=3)
        self.att_listbox.pack(side="left", fill="x", expand=True, padx=4, pady=4)

        att_btns = ttk.Frame(self.att_frame)
        att_btns.pack(side="right", fill="y", padx=4, pady=4)
        self.add_att_btn = ttk.Button(att_btns, command=self._add_attachment)
        self.add_att_btn.pack(fill="x", pady=2)
        self.rem_att_btn = ttk.Button(att_btns, command=self._remove_attachment)
        self.rem_att_btn.pack(fill="x", pady=2)

        # Question area.
        q_frame = ttk.Frame(self.chat_area)
        q_frame.pack(fill="x", padx=8, pady=4)
        self.question_text = tk.Text(q_frame, height=3, wrap="word", font=("Segoe UI", 10))
        self.question_text.pack(side="left", fill="x", expand=True)
        self.question_text.bind("<Return>", self._on_enter_press)
        self.ask_btn = ttk.Button(q_frame, command=self._ask)
        self.ask_btn.pack(side="right", padx=4, fill="y")

        # Answer area.
        a_frame = ttk.Frame(self.chat_area)
        a_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.status_var = tk.StringVar(value="")
        self.status_label = ttk.Label(a_frame, textvariable=self.status_var, foreground="blue")
        self.status_label.pack(anchor="w")
        self.answer_text = tk.Text(a_frame, wrap="word", state="disabled", font=("Segoe UI", 11))
        self.answer_text.pack(side="left", fill="both", expand=True)
        self.save_ans_btn = ttk.Button(a_frame, command=self._save_answer)
        self.save_ans_btn.pack(side="right", fill="y", padx=4)

        # Tags for RTL / LTR / code blocks.
        self.answer_text.tag_configure("rtl", justify="right")
        self.answer_text.tag_configure("ltr", justify="left")
        self.answer_text.tag_configure(
            "code_bg", background="#1e1e1e", foreground="#d4d4d4", font=("Consolas", 10),
        )

    # ------------------------------------------------------------------ #
    #  Background init                                                    #
    # ------------------------------------------------------------------ #
    def _init_retriever(self, data_dir) -> None:
        try:
            self.retriever = Retriever(data_dir, cfg=self.config_data)
            print("[INFO] Database loaded successfully.", flush=True)
        except Exception as exc:
            print(f"[ERROR] Failed to load database: {exc}", flush=True)

    # ------------------------------------------------------------------ #
    #  Asking                                                             #
    # ------------------------------------------------------------------ #
    def _on_enter_press(self, event) -> str:
        if not event.state & 0x1:  # Plain Enter asks; Shift+Enter newline.
            self._ask()
            return "break"
        return ""

    def _ask(self) -> None:
        if self.is_thinking or not self.current_chat_id:
            return
        question = self.question_text.get("1.0", "end").strip()
        if not question:
            return

        # Pin the chat now, so switching chats mid-answer cannot misplace it.
        chat_id = self.current_chat_id
        mode = self.mode_var.get()
        use_web = self.use_web_var.get()

        self.is_thinking = True
        self.ask_btn.configure(state="disabled")
        self.status_var.set(i18n.t("thinking"))

        self.chat_mgr.save_message(chat_id, "user", question)

        self.answer_text.configure(state="normal")
        self.answer_text.insert("end", i18n.t("chat_you") + "\n", "ltr")
        self.answer_text.insert("end", question + "\n\n", "ltr")
        self.answer_text.insert("end", i18n.t("chat_ai") + "\n", "ltr")
        self.answer_text.see("end")

        self.question_text.delete("1.0", "end")
        threading.Thread(
            target=self._process_query, args=(question, mode, use_web, chat_id), daemon=True,
        ).start()

    def _process_query(self, question: str, mode: str, use_web: bool, chat_id: str) -> None:
        try:
            context_chunks: list[dict] = []
            if mode in ("books", "both"):
                if self.retriever is None:
                    raise RuntimeError(i18n.t("db_still_loading"))
                context_chunks = self.retriever.search(question, mode=mode, chat_id=chat_id)

            answer = generate_response(
                question, context_chunks, mode, use_web, cfg=self.config_data,
            )
            self.after(0, self._display_answer, answer, context_chunks, chat_id)
        except EmbeddingError:
            # Unreachable Ollama server during query embedding: show one
            # clear, localized line instead of a raw connection traceback.
            self.after(0, self._display_error, i18n.t("ask_server_down"))
        except Exception as exc:
            self.after(0, self._display_error, str(exc))

    # ------------------------------------------------------------------ #
    #  Rich text rendering                                                #
    # ------------------------------------------------------------------ #
    def _insert_plain_text(self, text: str) -> None:
        """Insert normal text, reshaping Persian lines for RTL display."""
        for line in text.split("\n"):
            if _RTL_CHAR_RE.search(line):
                bidi_text = get_display(arabic_reshaper.reshape(line))
                self.answer_text.insert("end", bidi_text + "\n", "rtl")
            else:
                self.answer_text.insert("end", line + "\n", "ltr")

    def _insert_rich_text(self, text: str) -> None:
        """Render text with fenced code blocks highlighted via Pygments."""
        position = 0
        for match in _CODE_BLOCK_RE.finditer(text):
            if text[position:match.start()]:
                self._insert_plain_text(text[position:match.start()])
            self._highlight_code(match.group(2), match.group(1) or "text")
            position = match.end()
        if text[position:]:
            self._insert_plain_text(text[position:])

    def _tag_for_token(self, token) -> str:
        """Return (and configure) a Tk tag for a Pygments token family."""
        for token_type, color in _CODE_COLORS:
            if token in token_type:
                tag = f"tok_{color[1:]}"
                self.answer_text.tag_configure(tag, foreground=color)
                return tag
        self.answer_text.tag_configure("tok_default", foreground=_CODE_DEFAULT_COLOR)
        return "tok_default"

    def _highlight_code(self, code: str, lang: str) -> None:
        """Insert a code block with syntax highlighting (fallback: plain)."""
        try:
            lexer = get_lexer_by_name(lang, stripall=False)
            for token, content in pygments.lex(code, lexer):
                self.answer_text.insert("end", content, ("code_bg", self._tag_for_token(token)))
            self.answer_text.insert("end", "\n")
        except Exception:
            self.answer_text.insert("end", code + "\n", "code_bg")

    # ------------------------------------------------------------------ #
    #  Answer / error display                                             #
    # ------------------------------------------------------------------ #
    def _display_answer(self, answer: str, context_chunks: list[dict], chat_id: str) -> None:
        self.status_var.set("")
        self._insert_rich_text(answer)

        sources: list[str] = []
        if self.show_sources_var.get() and context_chunks:
            self.answer_text.insert("end", "\n\n" + "=" * 40 + "\n")
            self.answer_text.insert("end", i18n.t("sources_label") + "\n")
            seen: set[str] = set()
            for chunk in context_chunks:
                source = i18n.t("source_line", chunk["book_name"], chunk["page"])
                if source not in seen:
                    sources.append(source)
                    self.answer_text.insert("end", source + "\n", "ltr")
                    seen.add(source)

        self.answer_text.insert("end", "\n\n")
        self.answer_text.configure(state="disabled")
        self.answer_text.see("end")

        self.chat_mgr.save_message(chat_id, "assistant", answer, sources)
        self.refresh_chat_list()
        self.ask_btn.configure(state="normal")
        self.is_thinking = False

    def _display_error(self, error_msg: str) -> None:
        self.status_var.set(i18n.t("error_status"))
        self.answer_text.configure(state="normal")
        self.answer_text.insert("end", i18n.t("system_error", error_msg) + "\n\n", "ltr")
        self.answer_text.configure(state="disabled")
        self.ask_btn.configure(state="normal")
        self.is_thinking = False

    # ------------------------------------------------------------------ #
    #  Saving the answer                                                  #
    # ------------------------------------------------------------------ #
    def _save_answer(self) -> None:
        content = self.answer_text.get("1.0", "end").strip()
        if not content:
            return
        initial_dir = "."
        if self.current_chat_id:
            initial_dir = str(data_path(self.config_data) / "chats" / self.current_chat_id)
        filepath = filedialog.asksaveasfilename(
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("Text File", "*.txt")],
            initialdir=initial_dir,
        )
        if not filepath:
            return
        try:
            Path(filepath).write_text(content, encoding="utf-8")
            messagebox.showinfo(i18n.t("saved_title"), i18n.t("answer_saved"))
        except Exception as exc:
            messagebox.showerror(i18n.t("error_title"), i18n.t("save_failed", exc))

    # ------------------------------------------------------------------ #
    #  Chat list & lifecycle                                              #
    # ------------------------------------------------------------------ #
    def refresh_chat_list(self) -> None:
        self.chat_listbox.delete(0, tk.END)
        self.chat_titles = []
        for chat in self.chat_mgr.list_chats():
            self.chat_listbox.insert(tk.END, chat.get("title", chat["id"]))
            self.chat_titles.append(chat["id"])

    def _new_chat(self) -> None:
        if self.current_chat_id and len(self.chat_mgr.load_messages(self.current_chat_id)) == 0:
            self.question_text.focus_set()
            return

        self.current_chat_id = self.chat_mgr.create_chat()
        self.refresh_chat_list()
        try:
            index = self.chat_titles.index(self.current_chat_id)
            self.chat_listbox.selection_clear(0, tk.END)
            self.chat_listbox.selection_set(index)
            self.chat_listbox.see(index)
        except ValueError:
            pass

        self.answer_text.configure(state="normal")
        self.answer_text.delete("1.0", "end")
        self.answer_text.configure(state="disabled")
        self.question_text.delete("1.0", "end")
        self._load_attachments()
        self.status_var.set("")
        self.question_text.focus_set()

    def _on_chat_select(self, _event=None) -> None:
        selection = self.chat_listbox.curselection()
        if not selection:
            return
        self.current_chat_id = self.chat_titles[selection[0]]
        self._load_messages()
        self._load_attachments()

    def _delete_chat(self) -> None:
        if not self.current_chat_id:
            return
        if not messagebox.askyesno(i18n.t("delete_confirm_title"), i18n.t("delete_chat_confirm")):
            return

        self.chat_mgr.delete_chat(self.current_chat_id)
        self.refresh_chat_list()
        if self.chat_titles:
            self.current_chat_id = self.chat_titles[0]
            self.chat_listbox.selection_set(0)
            self._on_chat_select()
        else:
            self.current_chat_id = None
            self._new_chat()

    def _load_messages(self) -> None:
        self.answer_text.configure(state="normal")
        self.answer_text.delete("1.0", "end")
        for message in self.chat_mgr.load_messages(self.current_chat_id):
            if message["role"] == "user":
                self.answer_text.insert("end", i18n.t("chat_you") + "\n", "ltr")
                self.answer_text.insert("end", message["content"] + "\n\n", "ltr")
            else:
                self.answer_text.insert("end", i18n.t("chat_ai") + "\n", "ltr")
                self._insert_rich_text(message["content"])
                self.answer_text.insert("end", "\n\n")
        self.answer_text.configure(state="disabled")
        self.answer_text.see("end")

    # ------------------------------------------------------------------ #
    #  Attachments                                                        #
    # ------------------------------------------------------------------ #
    def _load_attachments(self) -> None:
        self.att_listbox.delete(0, tk.END)
        self.current_attachments = []
        if not self.current_chat_id:
            return
        for attachment in self.chat_mgr.get_attachments(self.current_chat_id):
            self.current_attachments.append(attachment)
            size_bytes = attachment["size"]
            size_str = f"{size_bytes / 1024:.1f} KB" if size_bytes >= 1024 else f"{size_bytes} bytes"
            self.att_listbox.insert(tk.END, f"{attachment['name']} ({size_str})")

    def _add_attachment(self) -> None:
        if not self.current_chat_id:
            return
        files = filedialog.askopenfilenames(title=i18n.t("select_files_title"))
        if not files:
            return
        self.status_var.set(i18n.t("processing_attachments"))
        chat_id = self.current_chat_id
        threading.Thread(target=self._att_worker, args=(files, chat_id), daemon=True).start()

    def _att_worker(self, files, chat_id: str) -> None:
        for file_path in files:
            result = process_attachment(
                Path(file_path), chat_id, data_path(self.config_data), cfg=self.config_data,
            )
            if result["status"] == "error":
                reason = result.get("reason", "")
                self.after(
                    0,
                    lambda r=reason: messagebox.showerror(i18n.t("error_title"), i18n.t("attach_failed", r)),
                )
        self.after(0, self._load_attachments)
        self.after(0, lambda: self.status_var.set(""))

    def _remove_attachment(self) -> None:
        selection = self.att_listbox.curselection()
        if not selection:
            return
        file_name = self.current_attachments[selection[0]]["name"]
        if not messagebox.askyesno(i18n.t("delete_confirm_title"), i18n.t("remove_file_confirm", file_name)):
            return

        self.status_var.set(i18n.t("removing"))
        chat_id = self.current_chat_id

        def _do_remove() -> None:
            success = remove_attachment(chat_id, file_name, data_path(self.config_data))
            if success:
                self.after(0, self._load_attachments)
                self.after(0, lambda: self.status_var.set(i18n.t("removed")))
            else:
                self.after(0, lambda: messagebox.showerror(i18n.t("error_title"), i18n.t("remove_failed")))
                self.after(0, lambda: self.status_var.set(""))

        threading.Thread(target=_do_remove, daemon=True).start()

    # ------------------------------------------------------------------ #
    #  Language refresh                                                   #
    # ------------------------------------------------------------------ #
    def rebuild_texts(self) -> None:
        self.top_frame.configure(text=i18n.t("mode_label"))
        self.rb_books.configure(text=i18n.t("mode_books"))
        self.rb_model.configure(text=i18n.t("mode_model"))
        self.rb_both.configure(text=i18n.t("mode_both"))
        self.chk_sources.configure(text=i18n.t("show_sources"))
        self.chk_web.configure(text=i18n.t("web_search_toggle"))
        self.ask_btn.configure(text=i18n.t("ask_button"))
        self.new_chat_btn.configure(text=i18n.t("new_chat"))
        self.del_chat_btn.configure(text=i18n.t("delete_chat"))
        self.save_ans_btn.configure(text=i18n.t("save_answer"))
        self.att_frame.configure(text=i18n.t("attachments_label"))
        self.add_att_btn.configure(text=i18n.t("add_file"))
        self.rem_att_btn.configure(text=i18n.t("remove_btn"))
