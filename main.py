#!/usr/bin/env python3
"""
main.py - RsyncGUI Application Entry Point.

A professional file transfer application using rsync over SSH,
built with Python and PyQt5 with a Material Design dark interface.

Usage:
    python main.py

Requirements:
    pip install -r requirements.txt
    sudo apt install rsync sshpass  (or equivalent)
"""

import sys
import os

# Ensure the project root is in sys.path so all modules resolve correctly
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtCore import Qt, QCoreApplication
from PyQt5.QtGui import QFont

from utils import log, APP_NAME, APP_VERSION


def load_stylesheet(app: QApplication) -> bool:
    """Load the QSS stylesheet from the resources directory."""
    qss_path = os.path.join(PROJECT_ROOT, "resources", "style.qss")
    try:
        with open(qss_path, "r", encoding="utf-8") as f:
            app.setStyleSheet(f.read())
        return True
    except FileNotFoundError:
        log.warning(f"Stylesheet not found at {qss_path}")
        return False


def check_dependencies() -> list[str]:
    """Return a list of missing system-level dependencies."""
    import shutil
    missing = []
    if not shutil.which("rsync"):
        missing.append("rsync  (sudo apt install rsync)")
    # sshpass is optional; only needed for password auth
    return missing


def main():
    # ── High-DPI support ─────────────────────────────────────────────────────
    QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("RsyncGUI")

    # Set application-wide font
    font = QFont("Ubuntu", 10)
    if not font.exactMatch():
        font = QFont("Segoe UI", 10)
    app.setFont(font)

    # Load stylesheet
    load_stylesheet(app)

    # Check system dependencies
    missing = check_dependencies()
    if missing:
        QMessageBox.warning(
            None,
            "Missing Dependencies",
            "The following required tools are not installed:\n\n"
            + "\n".join(f"  • {m}" for m in missing)
            + "\n\nPlease install them and restart the application.",
        )

    # Import and launch main window
    from ui.main_window import MainWindow
    window = MainWindow()
    window.show()

    log.info(f"{APP_NAME} {APP_VERSION} — UI launched.")
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
