"""
ui/log_panel.py - Log display panel with colored output and export functionality.
"""

from datetime import datetime
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit,
    QPushButton, QLabel, QFileDialog, QCheckBox
)
from PyQt5.QtGui import QTextCharFormat, QColor, QFont, QTextCursor
from PyQt5.QtCore import Qt


# Color scheme for log levels
LOG_COLORS = {
    "info":    "#A0FFA0",   # Soft green
    "warn":    "#FFD080",   # Amber
    "error":   "#FF7070",   # Soft red
    "debug":   "#7090C0",   # Muted blue
    "success": "#00FF88",   # Bright green
    "command": "#80D0FF",   # Cyan
}


class LogPanel(QWidget):
    """
    Terminal-style log panel with:
    - Colored output by level
    - Auto-scroll toggle
    - Clear and Save buttons
    - Line count display
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._line_count = 0
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # Toolbar
        toolbar = QHBoxLayout()

        hdr = QLabel("TRANSFER LOG")
        hdr.setProperty("class", "stat-label")
        toolbar.addWidget(hdr)
        toolbar.addStretch()

        self.lbl_lines = QLabel("0 lines")
        self.lbl_lines.setProperty("class", "subheading")
        toolbar.addWidget(self.lbl_lines)

        self.check_autoscroll = QCheckBox("Auto-scroll")
        self.check_autoscroll.setChecked(True)
        toolbar.addWidget(self.check_autoscroll)

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self.clear)
        toolbar.addWidget(self.btn_clear)

        self.btn_save = QPushButton("💾 Save Log")
        self.btn_save.clicked.connect(self._save_log)
        toolbar.addWidget(self.btn_save)

        layout.addLayout(toolbar)

        # Log text area
        self.text_area = QPlainTextEdit()
        self.text_area.setReadOnly(True)
        self.text_area.setMaximumBlockCount(5000)  # Prevent memory bloat
        font = QFont("JetBrains Mono", 11)
        if not font.exactMatch():
            font = QFont("Fira Code", 11)
        if not font.exactMatch():
            font = QFont("Consolas", 11)
        self.text_area.setFont(font)
        layout.addWidget(self.text_area, 1)

    # ── Public API ─────────────────────────────────────────────────────────────
    def append(self, text: str, level: str = "info"):
        """
        Append a line to the log with color corresponding to the log level.
        Thread-safe when called from the main thread via Qt signals.
        """
        if not text.strip():
            return

        timestamp = datetime.now().strftime("%H:%M:%S")
        full_line = f"[{timestamp}] {text}"

        color = LOG_COLORS.get(level, LOG_COLORS["info"])
        html = (
            f'<span style="color:{color}; font-family: monospace;">'
            f'{self._escape(full_line)}</span>'
        )

        cursor = self.text_area.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertHtml(html + "<br/>")

        self._line_count += 1
        self.lbl_lines.setText(f"{self._line_count} lines")

        if self.check_autoscroll.isChecked():
            self.text_area.ensureCursorVisible()
            scrollbar = self.text_area.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

    def append_command(self, cmd: str):
        """Display the rsync command being executed."""
        self.append(f"$ {cmd}", level="command")

    def append_separator(self, label: str = ""):
        """Add a visual separator line."""
        sep = "─" * 60
        if label:
            sep = f"─── {label} " + "─" * max(0, 50 - len(label))
        self.append(sep, level="debug")

    def clear(self):
        self.text_area.clear()
        self._line_count = 0
        self.lbl_lines.setText("0 lines")

    def get_text(self) -> str:
        return self.text_area.toPlainText()

    # ── Private Helpers ────────────────────────────────────────────────────────
    @staticmethod
    def _escape(text: str) -> str:
        return (text
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace(" ", "&nbsp;")
                .replace("\t", "&nbsp;&nbsp;&nbsp;&nbsp;"))

    def _save_log(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Log File",
            f"rsync-log-{datetime.now().strftime('%Y%m%d-%H%M%S')}.txt",
            "Text Files (*.txt);;All Files (*)"
        )
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(self.text_area.toPlainText())
                self.append(f"Log saved to: {path}", level="success")
            except OSError as e:
                self.append(f"Failed to save log: {e}", level="error")
