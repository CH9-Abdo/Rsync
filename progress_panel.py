"""
ui/progress_panel.py - Real-time transfer progress display panel.
Shows global progress bar, speed, ETA, and per-file stats.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QFrame
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

from transfer import TransferProgress
from utils import format_size, format_speed, format_eta


class StatCard(QFrame):
    """A single metric display card (label + value)."""

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self.setProperty("class", "card-accent")
        self.setFixedHeight(72)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)

        self.lbl_label = QLabel(label.upper())
        self.lbl_label.setProperty("class", "stat-label")
        self.lbl_label.setAlignment(Qt.AlignCenter)

        self.lbl_value = QLabel("—")
        self.lbl_value.setProperty("class", "stat-value")
        self.lbl_value.setAlignment(Qt.AlignCenter)
        font = QFont()
        font.setPointSize(16)
        font.setBold(True)
        self.lbl_value.setFont(font)

        layout.addWidget(self.lbl_label)
        layout.addWidget(self.lbl_value)

    def set_value(self, text: str):
        self.lbl_value.setText(text)


class ProgressPanel(QWidget):
    """
    Displays:
    - Main progress bar with percentage
    - Stat cards: speed, transferred, total size, ETA, files done
    - Current file being transferred
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # ── Main Progress Bar ─────────────────────────────────────────────────
        prog_container = QFrame()
        prog_container.setProperty("class", "card")
        prog_inner = QVBoxLayout(prog_container)
        prog_inner.setContentsMargins(16, 12, 16, 12)
        prog_inner.setSpacing(8)

        # Top row: label + percentage
        top_row = QHBoxLayout()
        self.lbl_progress_title = QLabel("TRANSFER PROGRESS")
        self.lbl_progress_title.setProperty("class", "stat-label")
        self.lbl_pct = QLabel("0%")
        self.lbl_pct.setStyleSheet("color: #00BCD4; font-size: 18px; font-weight: 700;")
        top_row.addWidget(self.lbl_progress_title)
        top_row.addStretch()
        top_row.addWidget(self.lbl_pct)
        prog_inner.addLayout(top_row)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedHeight(12)
        prog_inner.addWidget(self.progress_bar)

        # Current file
        self.lbl_current_file = QLabel("Idle")
        self.lbl_current_file.setProperty("class", "subheading")
        self.lbl_current_file.setMaximumWidth(600)
        self.lbl_current_file.setWordWrap(False)
        prog_inner.addWidget(self.lbl_current_file)

        layout.addWidget(prog_container)

        # ── Stat Cards Row ────────────────────────────────────────────────────
        cards_row = QHBoxLayout()
        cards_row.setSpacing(8)

        self.card_speed    = StatCard("Speed")
        self.card_sent     = StatCard("Transferred")
        self.card_total    = StatCard("Total Size")
        self.card_eta      = StatCard("ETA")
        self.card_files    = StatCard("Files Done")

        for card in (self.card_speed, self.card_sent, self.card_total,
                     self.card_eta, self.card_files):
            cards_row.addWidget(card, 1)

        layout.addLayout(cards_row)

    # ── Public API ─────────────────────────────────────────────────────────────
    def update_progress(self, progress: TransferProgress):
        """Update all display elements with a new progress snapshot."""
        pct = min(progress.percent, 100)
        self.progress_bar.setValue(pct)
        self.lbl_pct.setText(f"{pct}%")

        self.card_speed.set_value(format_speed(progress.speed_bytes))
        self.card_sent.set_value(format_size(progress.bytes_transferred))
        self.card_total.set_value(
            format_size(progress.total_bytes) if progress.total_bytes else "—"
        )
        self.card_eta.set_value(format_eta(progress.eta_seconds))

        if progress.files_total > 0:
            self.card_files.set_value(
                f"{progress.files_done}/{progress.files_total}"
            )
        else:
            self.card_files.set_value("—")

        if progress.current_file:
            short = progress.current_file.split("/")[-1]
            self.lbl_current_file.setText(f"↗  {short}")
        else:
            self.lbl_current_file.setText("")

    def reset(self):
        """Reset all stats to initial state."""
        self.progress_bar.setValue(0)
        self.lbl_pct.setText("0%")
        self.lbl_current_file.setText("Idle")
        for card in (self.card_speed, self.card_sent, self.card_total,
                     self.card_eta, self.card_files):
            card.set_value("—")

    def set_status_text(self, text: str):
        self.lbl_current_file.setText(text)
