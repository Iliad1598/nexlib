# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — gui/tab_manage.py
#  Book management tab: library path selection, live scanning with stats,
#  category/status filters and background indexing of selected books.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Book management tab of the nexlib GUI."""

from __future__ import annotations

import threading
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from config import DEFAULTS, data_path, ollama_base_url, save_config
from core.db_sync import sync_database
from core.indexer import process_book
from core.pdf_scanner import Book, list_categories, safe_file_stem, scan_library
from core.vector_store import check_ollama
from i18n import i18n


class ManageTab(ttk.Frame):
    """Library browser with live statistics and background indexing."""

    def __init__(self, parent, config: dict, on_lang_change=None):
        super().__init__(parent)
        self.config_data = config
        self.on_lang_change = on_lang_change
        self.books: list[Book] = []
        self.categories: list[str] = []
        self.is_indexing = False
        self.is_scanning = False
        self._data_dir: Path | None = None

        self._build_widgets()
        self.rebuild_texts()

        # Delayed first scan so it does not fight the chat tab over the DB.
        if self.path_var.get():
            self.after(3000, self.refresh)

    # ------------------------------------------------------------------ #
    #  Construction                                                       #
    # ------------------------------------------------------------------ #
    def _build_widgets(self) -> None:
        # --- Top: library path ---
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=6)
        self.path_label = ttk.Label(top)
        self.path_label.pack(side="right", padx=4)
        self.path_var = tk.StringVar(value=self.config_data.get("library_path", ""))
        self.path_entry = ttk.Entry(top, textvariable=self.path_var, state="readonly")
        self.path_entry.pack(side="right", fill="x", expand=True, padx=4)
        self.change_btn = ttk.Button(top, command=self._choose_folder)
        self.change_btn.pack(side="right", padx=4)

        # --- Live statistics bar ---
        stats_frame = ttk.Frame(self)
        stats_frame.pack(fill="x", padx=8, pady=2)
        self.stats_var = tk.StringVar(value="")
        self.stats_label = ttk.Label(
            stats_frame, textvariable=self.stats_var,
            font=("Segoe UI", 10, "bold"), foreground="#2c3e50",
        )
        self.stats_label.pack(side="right")

        # --- Filters ---
        filt = ttk.Frame(self)
        filt.pack(fill="x", padx=8, pady=(4, 6))

        self.refresh_btn = ttk.Button(filt, command=self.refresh)
        self.refresh_btn.pack(side="right", padx=4)

        self.select_all_btn = ttk.Button(filt, command=self._select_all)
        self.select_all_btn.pack(side="right", padx=4)

        self.status_filter_var = tk.StringVar(value=i18n.t("all_categories"))
        self.status_filter_combo = ttk.Combobox(
            filt, textvariable=self.status_filter_var, state="readonly", width=18,
        )
        self.status_filter_combo.pack(side="right", padx=(12, 4))
        self.status_filter_combo.bind("<<ComboboxSelected>>", lambda _e: self._populate_tree())

        self.cat_var = tk.StringVar(value="")
        self.cat_combo = ttk.Combobox(filt, textvariable=self.cat_var, state="readonly", width=20)
        self.cat_combo.pack(side="right", padx=4)
        self.cat_combo.bind("<<ComboboxSelected>>", lambda _e: self._populate_tree())

        self.cat_label = ttk.Label(filt)
        self.cat_label.pack(side="right", padx=(12, 4))

        # --- Books table ---
        table_frame = ttk.Frame(self)
        table_frame.pack(fill="both", expand=True, padx=8, pady=4)

        columns = ("name", "category", "size", "status")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="extended")
        self.tree.pack(side="right", fill="both", expand=True)

        self.tree.bind("<Control-a>", self._select_all)
        self.tree.bind("<Control-A>", self._select_all)
        self.tree.bind("<<TreeviewSelect>>", self._on_selection_change)

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.column("name", width=380, anchor="w")
        self.tree.column("category", width=120, anchor="center")
        self.tree.column("size", width=80, anchor="center")
        self.tree.column("status", width=120, anchor="center")

        # --- Bottom: actions & progress ---
        btns = ttk.Frame(self)
        btns.pack(fill="x", padx=8, pady=(4, 8))

        self.index_btn = ttk.Button(btns, command=self._start_indexing)
        self.index_btn.pack(side="right", padx=4)

        self.selection_var = tk.StringVar(value=i18n.t("selected_count", 0))
        self.selection_label = ttk.Label(btns, textvariable=self.selection_var, font=("Segoe UI", 9, "bold"))
        self.selection_label.pack(side="right", padx=10)

        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill="x", padx=8, pady=(0, 4))

        self.status_var = tk.StringVar(value="")
        self.status_label = ttk.Label(self, textvariable=self.status_var, anchor="e")
        self.status_label.pack(fill="x", padx=8, pady=(0, 6))

    # ------------------------------------------------------------------ #
    #  Selection helpers                                                  #
    # ------------------------------------------------------------------ #
    def _on_selection_change(self, _event=None) -> None:
        count = len(self.tree.selection())
        self.selection_var.set(i18n.t("selected_count", count))

    def _select_all(self, _event=None) -> str:
        if not self.is_indexing and not self.is_scanning:
            self.tree.selection_set(self.tree.get_children())
        return "break"

    # ------------------------------------------------------------------ #
    #  Library scanning                                                   #
    # ------------------------------------------------------------------ #
    def _choose_folder(self) -> None:
        current = self.path_var.get() or str(Path.home())
        folder = filedialog.askdirectory(initialdir=current, title=i18n.t("select_folder_title"))
        if not folder:
            return
        self.path_var.set(folder)
        self.config_data["library_path"] = folder
        # Create the RAG data folder right inside the selected library path,
        # so a freshly chosen library is ready without manual setup.
        try:
            data_path(self.config_data).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(i18n.t("error_title"), i18n.t("scan_error", exc))
        save_config(self.config_data)
        self.refresh()

    def refresh(self) -> None:
        if self.is_scanning or self.is_indexing:
            return

        root = self.path_var.get()
        if not root or not Path(root).exists():
            self.status_var.set(i18n.t("no_library"))
            return

        self.is_scanning = True
        self.refresh_btn.configure(state="disabled")
        self.select_all_btn.configure(state="disabled")
        self.index_btn.configure(state="disabled")
        self.change_btn.configure(state="disabled")

        self.status_var.set(i18n.t("scanning"))
        threading.Thread(target=self._scan_worker, args=(root,), daemon=True).start()

    def _scan_worker(self, root: str) -> None:
        try:
            books = scan_library(root, self.config_data.get("data_folder_name", "RagData"))

            data_dir = data_path(self.config_data)
            self._data_dir = data_dir
            stats = sync_database(data_dir)
            if stats.get("tmp", 0) > 0:
                print(f"[DB SYNC] Cleaned {stats['tmp']} temp files.", flush=True)

            self.after(0, self._on_scan_complete, books)
        except Exception as exc:
            traceback.print_exc()
            message = i18n.t("scan_error", exc)
            self.after(0, lambda: self.status_var.set(message))
            self.after(0, self._enable_ui)

    def _on_scan_complete(self, books: list[Book]) -> None:
        self.books = books
        self.categories = list_categories(self.books)

        values = [i18n.t("all_categories")] + self.categories
        self.cat_combo.configure(values=values)
        if not self.cat_var.get() or self.cat_var.get() not in values:
            self.cat_var.set(values[0])

        self._populate_tree()
        self.status_var.set(i18n.t("scan_summary", len(self.books), len(self.categories)))
        self._enable_ui()

    def _enable_ui(self) -> None:
        self.is_scanning = False
        self.refresh_btn.configure(state="normal")
        self.select_all_btn.configure(state="normal")
        self.index_btn.configure(state="normal")
        self.change_btn.configure(state="normal")

    # ------------------------------------------------------------------ #
    #  Status & table                                                     #
    # ------------------------------------------------------------------ #
    def _get_book_status(self, book: Book) -> str:
        """Classify a book as indexed / needs_ocr / not_indexed."""
        if self._data_dir is None:
            self._data_dir = data_path(self.config_data)
        stem = safe_file_stem(book.category, book.name)
        chunks_file = self._data_dir / "chunks" / f"{stem}.json"

        if chunks_file.exists():
            return "indexed"
        if not book.has_text:
            return "needs_ocr"
        return "not_indexed"

    def _update_stats(self) -> None:
        counters = {"indexed": 0, "needs_ocr": 0, "not_indexed": 0}
        for book in self.books:
            counters[self._get_book_status(book)] += 1

        self.stats_var.set(i18n.t(
            "stats_summary",
            total=len(self.books),
            indexed=counters["indexed"],
            pending=counters["not_indexed"],
            ocr=counters["needs_ocr"],
        ))

    def _populate_tree(self) -> None:
        # Preserve the current selection across table rebuilds.
        selected_paths: set[str] = set()
        for item in self.tree.selection():
            tags = self.tree.item(item, "tags")
            if tags:
                selected_paths.add(tags[0])

        for row in self.tree.get_children():
            self.tree.delete(row)

        selected_cat = self.cat_var.get()
        all_label = i18n.t("all_categories")

        status_labels = {
            "indexed": i18n.t("status_indexed"),
            "not_indexed": i18n.t("status_not_indexed"),
            "needs_ocr": i18n.t("status_no_text"),
        }
        status_filter = self.status_filter_combo.get()

        for book in self.books:
            if selected_cat and selected_cat != all_label and book.category != selected_cat:
                continue

            status_code = self._get_book_status(book)
            current_status = status_labels[status_code]

            # Apply the optional status filter.
            if status_filter != all_label and status_filter != current_status:
                continue

            path_str = str(book.path)
            item = self.tree.insert("", "end", values=(
                book.name,
                book.category,
                f"{book.size_mb:.1f} MB",
                current_status,
            ), tags=(path_str,))

            if path_str in selected_paths:
                self.tree.selection_add(item)

        self._update_stats()
        self._on_selection_change()

    # ------------------------------------------------------------------ #
    #  Indexing                                                           #
    # ------------------------------------------------------------------ #
    def _start_indexing(self) -> None:
        if self.is_indexing or self.is_scanning:
            return

        selected_items = self.tree.selection()
        if not selected_items:
            messagebox.showinfo(i18n.t("info_title"), i18n.t("please_select_books"))
            return

        self.is_indexing = True
        self.index_btn.configure(state="disabled")
        self.select_all_btn.configure(state="disabled")
        self.refresh_btn.configure(state="disabled")
        self._pending_selection = list(selected_items)

        self.status_var.set(i18n.t("status_checking"))

        # Preflight the embedding server BEFORE the expensive pipeline: a
        # down server must abort here, not after hundreds of failed chunks.
        self._preflight_generation = getattr(self, "_preflight_generation", 0) + 1
        generation = self._preflight_generation
        url = ollama_base_url(self.config_data)
        model = self.config_data.get("embedding_model", DEFAULTS["embedding_model"])

        def preflight_worker() -> None:
            status, detail = check_ollama(url, model)
            self.after(0, self._on_preflight_done, generation, status, detail)

        threading.Thread(target=preflight_worker, daemon=True).start()

    def _on_preflight_done(self, generation: int, status: str, detail: str) -> None:
        if generation != self._preflight_generation:
            return  # stale check (user re-clicked meanwhile)

        if status == "server_down":
            self._reset_indexing_ui()
            self.status_var.set(i18n.t("indexing_aborted_server"))
            messagebox.showerror(
                i18n.t("preflight_title"),
                i18n.t(
                    "preflight_server_down",
                    url=ollama_base_url(self.config_data),
                    model=self.config_data.get("embedding_model", DEFAULTS["embedding_model"]),
                ),
            )
            return
        if status == "model_missing":
            self._reset_indexing_ui()
            self.status_var.set(i18n.t("indexing_aborted_server"))
            messagebox.showerror(
                i18n.t("preflight_title"),
                i18n.t(
                    "preflight_model_missing",
                    model=self.config_data.get("embedding_model", DEFAULTS["embedding_model"]),
                    available=detail or "-",
                ),
            )
            return

        # Server is fine: make sure the RAG data folder exists, then start.
        try:
            (self._data_dir or data_path(self.config_data)).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass  # indexer creates it on demand as well

        by_path = {str(book.path): book for book in self.books}
        books_to_index: list[Book] = []
        for item in self._pending_selection:
            tags = self.tree.item(item, "tags")
            if tags and tags[0] in by_path:
                books_to_index.append(by_path[tags[0]])

        self.progress["value"] = 0
        self.progress["maximum"] = max(len(books_to_index), 1)
        threading.Thread(target=self._index_worker, args=(books_to_index,), daemon=True).start()

    def _index_worker(self, books_to_index: list[Book]) -> None:
        data_dir = self._data_dir or data_path(self.config_data)
        chunk_size = self.config_data.get("chunk_size", 500)
        chunk_overlap = self.config_data.get("chunk_overlap", 50)

        failed_books: list[str] = []
        total_books = len(books_to_index)
        server_down = False

        for index, book in enumerate(books_to_index):
            if not self.is_indexing:
                break

            status_text = i18n.t("processing_book", book.name)
            self.after(0, lambda text=status_text: self.status_var.set(text))

            # Per-batch embedding progress inside the current book.
            def progress_cb(done: int, total: int, _base=index, _name=book.name) -> None:
                self.after(
                    0, self._on_book_progress, _base, _name, done, total, total_books,
                )

            result = process_book(book, data_dir, chunk_size, chunk_overlap, progress_cb=progress_cb)

            if result.get("status") == "error":
                failed_books.append(f"{book.name} ({result.get('reason')})")
                if result.get("reason") == "embedding_server":
                    # Remaining books would all fail the same way — stop now.
                    server_down = True
                    break

            self.after(0, self._update_progress, index + 1, result.get("chunks", 0))
            self.after(0, self._populate_tree)

        self.after(0, self._finish_indexing, failed_books, server_down)

    def _on_book_progress(
        self, base_index: int, book_name: str, done: int, total: int, total_books: int,
    ) -> None:
        """Show fine-grained progress for the embedding phase of one book."""
        fraction = done / max(total, 1)
        self.progress["value"] = min(base_index + fraction, total_books)
        self.status_var.set(i18n.t("embedding_progress", done=done, total=total, book=book_name))

    def _update_progress(self, current: int, chunks: int) -> None:
        self.progress["value"] = current
        if chunks > 0:
            self.status_var.set(i18n.t("processed_progress", current, chunks))
        else:
            self.status_var.set(i18n.t("processed_progress_err", current))

    def _reset_indexing_ui(self) -> None:
        self.is_indexing = False
        self.index_btn.configure(state="normal")
        self.select_all_btn.configure(state="normal")
        self.refresh_btn.configure(state="normal")
        self.progress["value"] = 0

    def _finish_indexing(self, failed_books: list[str], server_down: bool = False) -> None:
        self._reset_indexing_ui()

        if server_down:
            self.status_var.set(i18n.t("indexing_aborted_server"))
            messagebox.showerror(
                i18n.t("preflight_title"),
                i18n.t(
                    "preflight_server_down",
                    url=ollama_base_url(self.config_data),
                    model=self.config_data.get("embedding_model", DEFAULTS["embedding_model"]),
                ),
            )
        elif failed_books:
            self.status_var.set(i18n.t("finished_with_errors", len(failed_books)))
            error_message = i18n.t("indexing_failed_list") + "\n".join(failed_books[:10])
            if len(failed_books) > 10:
                error_message += "\n" + i18n.t("and_more", len(failed_books) - 10)
            messagebox.showwarning(i18n.t("indexing_errors"), error_message)
        else:
            self.status_var.set(i18n.t("indexing_success"))

        self._populate_tree()

    # ------------------------------------------------------------------ #
    #  Language refresh                                                   #
    # ------------------------------------------------------------------ #
    def rebuild_texts(self) -> None:
        self.path_label.configure(text=i18n.t("library_path_label"))
        self.change_btn.configure(text=i18n.t("change_button"))
        self.refresh_btn.configure(text=i18n.t("refresh_button"))
        self.select_all_btn.configure(text=i18n.t("select_all"))
        self.cat_label.configure(text=i18n.t("filter_category"))
        self.index_btn.configure(text=i18n.t("index_selected"))

        self.tree.heading("name", text=i18n.t("col_name"))
        self.tree.heading("category", text=i18n.t("col_category"))
        self.tree.heading("size", text=i18n.t("col_size"))
        self.tree.heading("status", text=i18n.t("col_status"))

        status_values = [
            i18n.t("all_categories"),
            i18n.t("status_indexed"),
            i18n.t("status_not_indexed"),
            i18n.t("status_no_text"),
        ]
        self.status_filter_combo.configure(values=status_values)
        if self.status_filter_var.get() not in status_values:
            self.status_filter_var.set(status_values[0])

        if self.categories:
            values = [i18n.t("all_categories")] + self.categories
            self.cat_combo.configure(values=values)
            if not self.cat_var.get():
                self.cat_var.set(values[0])

        # Re-translate the currently visible texts as well.
        self._update_stats()
        self._on_selection_change()
