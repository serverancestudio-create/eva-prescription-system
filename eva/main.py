"""
Application entry point.

Startup sequence:
1. Install global exception hook and no-scroll filter.
2. Optional password gate (if set in Settings → Security).
3. Build MainWindow and enter the Qt event loop.

License / activation code has been intentionally removed so the software
can be distributed freely for evaluation and clinic use.
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from eva.core.settings import SettingsManager
from eva.core.styles import generate_stylesheet
from eva.core.utils import global_exception_hook
from eva.ui.main_window import MainWindow
from eva.ui.password_dialog import run_app_password_gate
from eva.ui.widgets import NoScrollFilter


def main() -> None:
    app = QApplication(sys.argv)
    sys.excepthook = global_exception_hook
    app.setOrganizationName("EvaClinic")
    if getattr(sys, "frozen", False):
        app.setApplicationName("Eva")
    else:
        app.setApplicationName("Eva-Dev")
    app.setStyle("Fusion")

    no_scroll_filter = NoScrollFilter(app)
    app.installEventFilter(no_scroll_filter)

    settings = SettingsManager()
    app.setStyleSheet(generate_stylesheet(settings))

    if not run_app_password_gate(settings):
        sys.exit(0)

    window = MainWindow(settings)
    window.show()
    # Recover draft after the window is visible so dialogs have a parent
    if hasattr(window, "prescription_page"):
        window.prescription_page.load_draft_if_exists()
        window.prescription_page._setup_patient_name_completer()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
