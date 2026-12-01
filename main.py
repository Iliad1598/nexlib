# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — main.py
#  Application entry point: loads settings, wires up logging and launches
#  the Tkinter GUI, persisting settings back to disk on exit.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Application entry point for nexlib."""

import tkinter as tk
from tkinter import messagebox

from config import load_config, save_config
from core.logging_setup import setup_logging
from gui.app import App
from i18n import i18n


def _report_startup_error(cfg, exc: Exception) -> None:
    """Show a friendly dialog when the GUI cannot be built (bad paths etc.)."""
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        i18n.t("startup_error_title"),
        i18n.t("bad_library_path_msg", path=cfg.get("library_path", ""), err=exc),
    )
    root.destroy()


def main() -> None:
    """Run the nexlib desktop application."""
    setup_logging()

    cfg = load_config()
    i18n.set_lang(cfg.get("language", "fa"))

    try:
        app = App(cfg)
    except OSError as exc:
        # Most common cause: the configured library path lives on a drive
        # that does not exist (e.g. after moving to a new computer).
        _report_startup_error(cfg, exc)
        return
    try:
        app.mainloop()
    finally:
        # Persist any settings changed while the application was running.
        save_config(app.config_data)


if __name__ == "__main__":
    main()
