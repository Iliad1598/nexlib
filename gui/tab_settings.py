# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — gui/tab_settings.py
#  Settings tab: library path (with folder picker), UI language, model
#  names, Ollama URL and processing resources, persisted through the
#  centralized config module.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Settings tab of the nexlib GUI."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from pathlib import Path

from config import DEFAULTS, save_config
from i18n import i18n

#: (key, fallback) pairs saved as integers from spinboxes.
_INT_FIELDS = {
    "num_thread": 8,
    "embed_workers": 4,
}


class SettingsTab(ttk.Frame):
    """Editable application settings with instant persistence."""

    def __init__(self, parent, config: dict, on_save=None, on_lang_change=None):
        super().__init__(parent)
        self.config_data = config
        self.on_save = on_save
        self.on_lang_change = on_lang_change

        self._build_widgets()
        self.rebuild_texts()

    # ------------------------------------------------------------------ #
    #  Construction                                                       #
    # ------------------------------------------------------------------ #
    def _build_widgets(self) -> None:
        frm = ttk.Frame(self)
        frm.pack(fill="x", padx=12, pady=12)

        cfg = self.config_data

        self.lib_var = tk.StringVar(value=str(cfg.get("library_path") or ""))
        self.lang_var = tk.StringVar(value=cfg.get("language", "fa"))
        self.llm_var = tk.StringVar(value=cfg.get("llm_model", ""))
        self.emb_var = tk.StringVar(value=cfg.get("embedding_model", ""))
        self.url_var = tk.StringVar(value=cfg.get("ollama_url", ""))
        self.thread_var = tk.IntVar(value=cfg.get("num_thread", 8))
        self.workers_var = tk.IntVar(value=cfg.get("embed_workers", 4))

        # Row 0: library path (+ folder picker, so users can point nexlib
        # at their own book collection without editing settings.json).
        self.l_lib = ttk.Label(frm)
        self.l_lib.grid(row=0, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(frm, textvariable=self.lib_var, width=40).grid(row=0, column=1, sticky="w", padx=6, pady=6)
        self.browse_btn = ttk.Button(frm, command=self._browse_library)
        self.browse_btn.grid(row=0, column=2, sticky="w", padx=6, pady=6)

        # Row 1: UI language.
        self.l_lang = ttk.Label(frm)
        self.l_lang.grid(row=1, column=0, sticky="e", padx=6, pady=6)
        self.cb_lang = ttk.Combobox(
            frm, textvariable=self.lang_var, values=("fa", "en"), width=10, state="readonly",
        )
        self.cb_lang.grid(row=1, column=1, sticky="w", padx=6, pady=6)
        self.cb_lang.bind("<<ComboboxSelected>>", self._lang_changed)

        # Rows 2-4: model names and Ollama URL.
        self.l_llm = ttk.Label(frm)
        self.l_llm.grid(row=2, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(frm, textvariable=self.llm_var, width=40).grid(row=2, column=1, sticky="w", padx=6, pady=6)

        self.l_emb = ttk.Label(frm)
        self.l_emb.grid(row=3, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(frm, textvariable=self.emb_var, width=40).grid(row=3, column=1, sticky="w", padx=6, pady=6)

        self.l_url = ttk.Label(frm)
        self.l_url.grid(row=4, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(frm, textvariable=self.url_var, width=40).grid(row=4, column=1, sticky="w", padx=6, pady=6)

        # Rows 5-6: processing resources.
        self.l_thread = ttk.Label(frm)
        self.l_thread.grid(row=5, column=0, sticky="e", padx=6, pady=6)
        ttk.Spinbox(frm, from_=1, to=32, textvariable=self.thread_var, width=10).grid(
            row=5, column=1, sticky="w", padx=6, pady=6,
        )

        self.l_workers = ttk.Label(frm)
        self.l_workers.grid(row=6, column=0, sticky="e", padx=6, pady=6)
        ttk.Spinbox(frm, from_=1, to=16, textvariable=self.workers_var, width=10).grid(
            row=6, column=1, sticky="w", padx=6, pady=6,
        )

        # Row 7: save button.
        self.save_btn = ttk.Button(frm, command=self._save)
        self.save_btn.grid(row=7, column=0, columnspan=2, pady=12)

    # ------------------------------------------------------------------ #
    #  Events                                                             #
    # ------------------------------------------------------------------ #
    def _lang_changed(self, _event=None) -> None:
        new_lang = self.lang_var.get()
        self.config_data["language"] = new_lang
        save_config(self.config_data)
        if self.on_lang_change:
            self.on_lang_change(new_lang)

    def _browse_library(self) -> None:
        """Open a folder picker and put the chosen path into the entry."""
        current = self.lib_var.get().strip() or str(Path.home())
        chosen = filedialog.askdirectory(title=i18n.t("select_folder_title"), initialdir=current)
        if chosen:
            self.lib_var.set(chosen)

    def _save(self) -> None:
        old_library = str(self.config_data.get("library_path") or "")
        self.config_data["library_path"] = (
            self.lib_var.get().strip() or str(DEFAULTS["library_path"])
        )
        self.config_data["language"] = self.lang_var.get()
        self.config_data["llm_model"] = self.llm_var.get()
        self.config_data["embedding_model"] = self.emb_var.get()
        self.config_data["ollama_url"] = self.url_var.get()
        self.config_data["num_thread"] = self._spin_int(self.thread_var, 1, 32, 8)
        self.config_data["embed_workers"] = self._spin_int(self.workers_var, 1, 16, 4)
        save_config(self.config_data)
        if self.on_save:
            self.on_save(self.config_data)
        if self.config_data["library_path"] != old_library:
            # Data folders of other tabs are bound at startup; a new library
            # path only takes effect after the app is restarted.
            messagebox.showinfo(i18n.t("saved_title"), i18n.t("restart_hint"))

    # ------------------------------------------------------------------ #
    #  Helpers                                                            #
    # ------------------------------------------------------------------ #
    @staticmethod
    def _spin_int(var: tk.IntVar, low: int, high: int, fallback: int) -> int:
        """Read a spinbox value safely, clamped and with a fallback."""
        try:
            value = int(var.get())
        except (tk.TclError, TypeError, ValueError):
            value = fallback
        return max(low, min(value, high))

    # ------------------------------------------------------------------ #
    #  Language refresh                                                   #
    # ------------------------------------------------------------------ #
    def rebuild_texts(self) -> None:
        self.l_lib.configure(text=i18n.t("library_path_label"))
        self.browse_btn.configure(text=i18n.t("change_button"))
        self.l_lang.configure(text=i18n.t("language_label"))
        self.l_llm.configure(text=i18n.t("llm_model_label"))
        self.l_emb.configure(text=i18n.t("embedding_model_label"))
        self.l_url.configure(text=i18n.t("ollama_url_label"))
        self.l_thread.configure(text=i18n.t("cpu_threads_label"))
        self.l_workers.configure(text=i18n.t("embed_workers_label"))
        self.save_btn.configure(text=i18n.t("save_button"))
