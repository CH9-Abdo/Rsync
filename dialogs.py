"""
ui/dialogs.py - Modal dialogs: conflict resolution, settings, about.
"""

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QGroupBox, QFormLayout, QSpinBox, QLineEdit,
    QDialogButtonBox, QTabWidget, QWidget, QComboBox,
    QRadioButton, QButtonGroup, QTextBrowser
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont, QPixmap

from utils import load_json, save_json, SETTINGS_FILE, APP_NAME, APP_VERSION


# ── Conflict Resolution Dialog ────────────────────────────────────────────────
class ConflictDialog(QDialog):
    """
    Shown when rsync reports a file already exists on the remote.
    User chooses: Overwrite / Skip / Cancel all.
    """
    OVERWRITE = "overwrite"
    SKIP      = "skip"
    CANCEL    = "cancel"

    def __init__(self, filename: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("File Already Exists")
        self.setMinimumWidth(420)
        self.choice = self.SKIP
        self.apply_to_all = False
        self._build_ui(filename)

    def _build_ui(self, filename: str):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)

        icon_row = QHBoxLayout()
        icon_lbl = QLabel("⚠️")
        icon_lbl.setFont(QFont("", 32))
        icon_lbl.setAlignment(Qt.AlignCenter)
        icon_row.addWidget(icon_lbl)
        layout.addLayout(icon_row)

        msg = QLabel(
            f"The file <b>{filename}</b> already exists on the remote server.\n"
            "What would you like to do?"
        )
        msg.setWordWrap(True)
        msg.setAlignment(Qt.AlignCenter)
        layout.addWidget(msg)

        self.check_all = QCheckBox("Apply this choice to all remaining conflicts")
        layout.addWidget(self.check_all, 0, Qt.AlignCenter)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_overwrite = QPushButton("⬆ Overwrite")
        btn_overwrite.setProperty("class", "warning")
        btn_overwrite.clicked.connect(lambda: self._choose(self.OVERWRITE))

        btn_skip = QPushButton("⏭ Skip")
        btn_skip.setProperty("class", "primary")
        btn_skip.clicked.connect(lambda: self._choose(self.SKIP))

        btn_cancel = QPushButton("✕ Cancel Transfer")
        btn_cancel.setProperty("class", "danger")
        btn_cancel.clicked.connect(lambda: self._choose(self.CANCEL))

        btn_row.addWidget(btn_overwrite)
        btn_row.addWidget(btn_skip)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)

    def _choose(self, choice: str):
        self.choice = choice
        self.apply_to_all = self.check_all.isChecked()
        self.accept()


# ── Settings Dialog ────────────────────────────────────────────────────────────
class SettingsDialog(QDialog):
    """Application-wide preferences dialog."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Settings")
        self.setMinimumSize(480, 360)
        self._settings = load_json(SETTINGS_FILE, default={})
        self._build_ui()
        self._load_settings()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        tabs = QTabWidget()

        # ── General tab ───────────────────────────────────────────────────────
        general_tab = QWidget()
        gen_layout = QVBoxLayout(general_tab)
        gen_form = QFormLayout()
        gen_form.setSpacing(10)

        self.combo_conflict = QComboBox()
        self.combo_conflict.addItems(["Ask each time", "Always overwrite",
                                      "Always skip"])
        gen_form.addRow("Default conflict:", self.combo_conflict)

        self.check_resume = QCheckBox("Resume interrupted transfers by default")
        gen_layout.addLayout(gen_form)
        gen_layout.addWidget(self.check_resume)

        self.check_notify = QCheckBox("Desktop notifications on completion")
        gen_layout.addWidget(self.check_notify)

        self.check_dark = QCheckBox("Dark mode (restart required)")
        self.check_dark.setChecked(True)
        gen_layout.addWidget(self.check_dark)

        gen_layout.addStretch()
        tabs.addTab(general_tab, "General")

        # ── Rsync tab ─────────────────────────────────────────────────────────
        rsync_tab = QWidget()
        rsync_layout = QFormLayout(rsync_tab)
        rsync_layout.setSpacing(10)

        self.edit_rsync_path = QLineEdit()
        self.edit_rsync_path.setPlaceholderText("/usr/bin/rsync")
        rsync_layout.addRow("rsync binary:", self.edit_rsync_path)

        self.edit_sshpass_path = QLineEdit()
        self.edit_sshpass_path.setPlaceholderText("/usr/bin/sshpass")
        rsync_layout.addRow("sshpass binary:", self.edit_sshpass_path)

        self.spin_history = QSpinBox()
        self.spin_history.setRange(5, 100)
        self.spin_history.setValue(20)
        rsync_layout.addRow("History size:", self.spin_history)

        tabs.addTab(rsync_tab, "Rsync")

        layout.addWidget(tabs)

        # Buttons
        btn_box = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self._save_settings)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _load_settings(self):
        s = self._settings
        conflict_map = {"ask": 0, "overwrite": 1, "skip": 2}
        self.combo_conflict.setCurrentIndex(
            conflict_map.get(s.get("default_conflict", "ask"), 0)
        )
        self.check_resume.setChecked(s.get("resume_by_default", True))
        self.check_notify.setChecked(s.get("desktop_notifications", True))
        self.edit_rsync_path.setText(s.get("rsync_path", ""))
        self.edit_sshpass_path.setText(s.get("sshpass_path", ""))
        self.spin_history.setValue(s.get("history_size", 20))

    def _save_settings(self):
        conflict_values = ["ask", "overwrite", "skip"]
        self._settings.update({
            "default_conflict": conflict_values[self.combo_conflict.currentIndex()],
            "resume_by_default": self.check_resume.isChecked(),
            "desktop_notifications": self.check_notify.isChecked(),
            "rsync_path": self.edit_rsync_path.text().strip(),
            "sshpass_path": self.edit_sshpass_path.text().strip(),
            "history_size": self.spin_history.value(),
        })
        save_json(SETTINGS_FILE, self._settings)
        self.accept()

    @staticmethod
    def get_settings() -> dict:
        return load_json(SETTINGS_FILE, default={
            "default_conflict": "ask",
            "resume_by_default": True,
            "desktop_notifications": True,
        })


# ── About Dialog ───────────────────────────────────────────────────────────────
class AboutDialog(QDialog):
    """Simple about dialog with app info."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setFixedSize(380, 280)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(12)

        logo = QLabel("📡")
        logo.setFont(QFont("", 48))
        logo.setAlignment(Qt.AlignCenter)
        layout.addWidget(logo)

        title = QLabel(APP_NAME)
        title.setFont(QFont("", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #00BCD4;")
        layout.addWidget(title)

        version = QLabel(f"Version {APP_VERSION}")
        version.setAlignment(Qt.AlignCenter)
        version.setStyleSheet("color: #9E9E9E;")
        layout.addWidget(version)

        desc = QLabel(
            "A professional rsync-over-SSH file transfer tool\n"
            "with Material Design interface."
        )
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #757575; font-size: 12px;")
        layout.addWidget(desc)

        tech = QLabel("Built with Python · PyQt5 · rsync · paramiko")
        tech.setAlignment(Qt.AlignCenter)
        tech.setStyleSheet("color: #555; font-size: 11px;")
        layout.addWidget(tech)

        btn = QPushButton("Close")
        btn.setProperty("class", "primary")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn, 0, Qt.AlignCenter)
