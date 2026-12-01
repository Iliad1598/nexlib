# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — gui/app.py
#  Main application window: font setup, language switcher in the top bar
#  and the three-tab notebook (Q&A, Manage Books, Settings).
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Main Tkinter window of nexlib."""

from __future__ import annotations

import threading

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from config import DEFAULTS, ollama_base_url
from core.vector_store import check_ollama
from i18n import i18n
from gui.tab_manage import ManageTab
from gui.tab_qa import QATab
from gui.tab_settings import SettingsTab

#: Tk font names whose family is normalized to Segoe UI.
_FONT_NAMES = ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont")

#: Label colors for the model status indicator: ok / missing / down / checking.
_STATUS_COLORS = {
    "ok": "#1e8e3e",
    "model_missing": "#f9ab00",
    "server_down": "#d93025",
    "checking": "#888888",
}

#: How often the model status is re-checked automatically (milliseconds).
_STATUS_INTERVAL_MS = 60_000


class App(tk.Tk):
    """Root window hosting all nexlib tabs."""

    def __init__(self, config: dict):
        super().__init__()
        self.config_data = config

        self._configure_fonts()
        self.geometry("1000x700")
        self.minsize(800, 550)

        self._build_top_bar()
        self._build_tabs()
        self._apply_texts()

    # ------------------------------------------------------------------ #
    #  Construction                                                       #
    # ------------------------------------------------------------------ #
    def _configure_fonts(self) -> None:
        """Normalize the default fonts (Segoe UI is ideal for Persian)."""
        for font_name in _FONT_NAMES:
            try:
                tkfont.nametofont(font_name).configure(family="Segoe UI", size=10)
            except tk.TclError:
                pass  # Font family not available on this system.

    def _build_top_bar(self) -> None:
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 0))

        self.lang_label = ttk.Label(top)
        self.lang_label.pack(side="right", padx=(0, 4))

        self.lang_var = tk.StringVar(value=self.config_data.get("language", "fa"))
        lang_combo = ttk.Combobox(
            top, textvariable=self.lang_var,
            values=("fa", "en"), width=5, state="readonly",
        )
        lang_combo.pack(side="right")
        lang_combo.bind("<<ComboboxSelected>>", self._on_lang_change)

        # Model status indicator: a colored dot + text on the left edge.
        # Clicking it re-checks immediately; it also refreshes automatically.
        self._status_generation = 0
        self._status_after_id: str | None = None
        self._last_status: tuple[str, str] | None = None
        self.status_var = tk.StringVar(value="")
        self.status_label = ttk.Label(top, textvariable=self.status_var, cursor="hand2")
        self.status_label.pack(side="left", padx=6)
        self.status_label.bind("<Button-1>", lambda _e: self.refresh_model_status())
        self.after(500, self.refresh_model_status)

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)

    # ------------------------------------------------------------------ #
    #  Model status                                                       #
    # ------------------------------------------------------------------ #
    def refresh_model_status(self) -> None:
        """Check the Ollama server in a background thread and update the dot."""
        self._status_generation += 1
        generation = self._status_generation

        if self._status_after_id is not None:
            try:
                self.after_cancel(self._status_after_id)
            except Exception:
                pass
            self._status_after_id = None

        self._set_status_text("checking")
        url = ollama_base_url(self.config_data)
        model = self.config_data.get("embedding_model", DEFAULTS["embedding_model"])

        def worker() -> None:
            status, detail = check_ollama(url, model)
            self.after(0, self._apply_model_status, generation, status, detail)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_model_status(self, generation: int, status: str, detail: str) -> None:
        """Apply a finished check unless a newer one already superseded it."""
        if generation != self._status_generation:
            return  # a newer check is in flight; drop this stale result

        self._last_status = (status, detail)
        self._set_status_text(status)

        # Re-check periodically so the indicator stays truthful.
        self._status_after_id = self.after(_STATUS_INTERVAL_MS, self.refresh_model_status)

    def _set_status_text(self, status: str) -> None:
        key = {
            "ok": "status_connected",
            "model_missing": "status_model_missing",
            "server_down": "status_disconnected",
            "checking": "status_checking",
        }.get(status, "status_checking")
        if status != "checking":
            self.status_var.set("● " + i18n.t(key))
        else:
            self.status_var.set(i18n.t(key))
        self.status_label.configure(foreground=_STATUS_COLORS.get(status, "#888888"))

    def _build_tabs(self) -> None:
        self.tab_qa = QATab(self.notebook, self.config_data, on_lang_change=self._rebuild_texts)
        self.tab_manage = ManageTab(self.notebook, self.config_data, on_lang_change=self._rebuild_texts)
        self.tab_settings = SettingsTab(
            self.notebook, self.config_data,
            on_save=self._on_settings_saved,
            on_lang_change=self._on_lang_change_from_settings,
        )

        self.notebook.add(self.tab_qa, text=i18n.t("tab_qa"))
        self.notebook.add(self.tab_manage, text=i18n.t("tab_manage"))
        self.notebook.add(self.tab_settings, text=i18n.t("tab_settings"))

    # ------------------------------------------------------------------ #
    #  Events                                                             #
    # ------------------------------------------------------------------ #
    def _on_lang_change(self, _event=None) -> None:
        new_lang = self.lang_var.get()
        i18n.set_lang(new_lang)
        self.config_data["language"] = new_lang
        self._apply_texts()

    def _on_lang_change_from_settings(self, new_lang: str) -> None:
        self.lang_var.set(new_lang)
        self._on_lang_change()

    def _on_settings_saved(self, new_config: dict) -> None:
        self.config_data.update(new_config)
        # Model/URL may have changed — re-check the server right away.
        self.refresh_model_status()

    # ------------------------------------------------------------------ #
    #  Text refresh                                                       #
    # ------------------------------------------------------------------ #
    def _apply_texts(self) -> None:
        self.title(i18n.t("app_title"))
        self.lang_label.configure(text=i18n.t("lang_short"))
        self.notebook.tab(0, text=i18n.t("tab_qa"))
        self.notebook.tab(1, text=i18n.t("tab_manage"))
        self.notebook.tab(2, text=i18n.t("tab_settings"))
        # Re-render the status label in the active language.
        if self._last_status is not None:
            self._set_status_text(self._last_status[0])
        self._rebuild_texts()

    def _rebuild_texts(self) -> None:
        """Propagate a language change to every tab."""
        for tab in (self.tab_qa, self.tab_manage, self.tab_settings):
            if hasattr(tab, "rebuild_texts"):
                tab.rebuild_texts()
