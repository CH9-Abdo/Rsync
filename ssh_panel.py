"""
ui/ssh_panel.py - SSH destination configuration panel.
Handles connection profiles, auth methods, and test connectivity.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
    QPushButton, QLineEdit, QSpinBox, QComboBox, QCheckBox,
    QGroupBox, QRadioButton, QButtonGroup, QFileDialog,
    QSizePolicy, QFrame
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon

from ssh import SSHProfile
from ssh.profiles import ProfileManager
from utils import find_ssh_keys, load_history


class SSHPanel(QWidget):
    """
    Provides UI controls for configuring the remote SSH destination.
    Emits profile_changed(SSHProfile) whenever any field is modified.
    """
    profile_changed = pyqtSignal(object)     # SSHProfile
    test_requested  = pyqtSignal(object)     # SSHProfile

    def __init__(self, profile_manager: ProfileManager, parent=None):
        super().__init__(parent)
        self.profile_manager = profile_manager
        self._loading = False  # Prevent signal loops while populating fields
        self._build_ui()
        self._load_profile_list()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # ── Profile selector ─────────────────────────────────────────────────
        profile_row = QHBoxLayout()
        self.combo_profiles = QComboBox()
        self.combo_profiles.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.combo_profiles.setToolTip("Select a saved connection profile")
        self.combo_profiles.currentTextChanged.connect(self._on_profile_selected)
        profile_row.addWidget(QLabel("Profile:"))
        profile_row.addWidget(self.combo_profiles, 1)

        self.btn_save_profile = QPushButton("💾 Save")
        self.btn_save_profile.setToolTip("Save current settings as a profile")
        self.btn_save_profile.clicked.connect(self._save_profile)
        profile_row.addWidget(self.btn_save_profile)

        self.btn_del_profile = QPushButton("🗑")
        self.btn_del_profile.setToolTip("Delete selected profile")
        self.btn_del_profile.setProperty("class", "danger")
        self.btn_del_profile.clicked.connect(self._delete_profile)
        profile_row.addWidget(self.btn_del_profile)

        layout.addLayout(profile_row)

        # ── Connection Settings group ─────────────────────────────────────────
        conn_group = QGroupBox("Connection Settings")
        conn_form = QFormLayout(conn_group)
        conn_form.setSpacing(8)
        conn_form.setLabelAlignment(Qt.AlignRight)

        self.edit_host = QLineEdit()
        self.edit_host.setPlaceholderText("192.168.1.100 or hostname.example.com")
        conn_form.addRow("Host / IP:", self.edit_host)

        self.spin_port = QSpinBox()
        self.spin_port.setRange(1, 65535)
        self.spin_port.setValue(22)
        self.spin_port.setFixedWidth(90)
        conn_form.addRow("SSH Port:", self.spin_port)

        self.edit_user = QLineEdit()
        self.edit_user.setPlaceholderText("username")
        conn_form.addRow("Username:", self.edit_user)

        self.edit_remote_path = QLineEdit()
        self.edit_remote_path.setPlaceholderText("/home/username/uploads/")
        conn_form.addRow("Destination Path:", self.edit_remote_path)

        layout.addWidget(conn_group)

        # ── Auth group ────────────────────────────────────────────────────────
        auth_group = QGroupBox("Authentication")
        auth_layout = QVBoxLayout(auth_group)
        auth_layout.setSpacing(8)

        # Radio buttons for auth method
        auth_toggle = QHBoxLayout()
        self.radio_password = QRadioButton("Password")
        self.radio_key      = QRadioButton("SSH Key")
        self.radio_password.setChecked(True)
        self._auth_group = QButtonGroup(self)
        self._auth_group.addButton(self.radio_password)
        self._auth_group.addButton(self.radio_key)
        auth_toggle.addWidget(self.radio_password)
        auth_toggle.addWidget(self.radio_key)
        auth_toggle.addStretch()
        auth_layout.addLayout(auth_toggle)

        # Password row
        self.password_widget = QWidget()
        pw_layout = QFormLayout(self.password_widget)
        pw_layout.setContentsMargins(0, 0, 0, 0)
        self.edit_password = QLineEdit()
        self.edit_password.setEchoMode(QLineEdit.Password)
        self.edit_password.setPlaceholderText("••••••••")
        pw_layout.addRow("Password:", self.edit_password)
        auth_layout.addWidget(self.password_widget)

        # Key row
        self.key_widget = QWidget()
        key_layout = QVBoxLayout(self.key_widget)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(4)

        key_row = QHBoxLayout()
        self.edit_key_path = QLineEdit()
        self.edit_key_path.setPlaceholderText("~/.ssh/id_ed25519")
        self.btn_browse_key = QPushButton("Browse…")
        self.btn_browse_key.clicked.connect(self._browse_key)
        key_row.addWidget(self.edit_key_path, 1)
        key_row.addWidget(self.btn_browse_key)
        key_layout.addLayout(key_row)

        # Quick-pick from discovered keys
        known = find_ssh_keys()
        if known:
            key_combo_row = QHBoxLayout()
            key_combo_row.addWidget(QLabel("Quick pick:"))
            self.combo_keys = QComboBox()
            self.combo_keys.addItem("— select —")
            for k in known:
                self.combo_keys.addItem(k)
            self.combo_keys.currentTextChanged.connect(
                lambda t: self.edit_key_path.setText(t) if t != "— select —" else None
            )
            key_combo_row.addWidget(self.combo_keys, 1)
            key_layout.addLayout(key_combo_row)

        passphrase_form = QFormLayout()
        passphrase_form.setContentsMargins(0, 0, 0, 0)
        self.edit_key_passphrase = QLineEdit()
        self.edit_key_passphrase.setEchoMode(QLineEdit.Password)
        self.edit_key_passphrase.setPlaceholderText("Key passphrase (if any)")
        passphrase_form.addRow("Passphrase:", self.edit_key_passphrase)
        key_layout.addLayout(passphrase_form)

        auth_layout.addWidget(self.key_widget)
        layout.addWidget(auth_group)

        # Toggle auth widgets
        self.key_widget.setVisible(False)
        self.radio_password.toggled.connect(
            lambda checked: self.password_widget.setVisible(checked)
        )
        self.radio_key.toggled.connect(
            lambda checked: self.key_widget.setVisible(checked)
        )

        # ── Transfer Options group ────────────────────────────────────────────
        opt_group = QGroupBox("Transfer Options")
        opt_form = QFormLayout(opt_group)
        opt_form.setSpacing(8)
        opt_form.setLabelAlignment(Qt.AlignRight)

        self.check_compress = QCheckBox("Enable compression (-z)")
        self.check_compress.setChecked(True)
        opt_form.addRow("", self.check_compress)

        bw_row = QHBoxLayout()
        self.spin_bwlimit = QSpinBox()
        self.spin_bwlimit.setRange(0, 1000000)
        self.spin_bwlimit.setValue(0)
        self.spin_bwlimit.setFixedWidth(90)
        self.spin_bwlimit.setSpecialValueText("Unlimited")
        bw_row.addWidget(self.spin_bwlimit)
        bw_row.addWidget(QLabel("KB/s"))
        bw_row.addStretch()
        opt_form.addRow("Bandwidth Limit:", bw_row)

        self.edit_extra_opts = QLineEdit()
        self.edit_extra_opts.setPlaceholderText("e.g. --delete --exclude=*.tmp")
        opt_form.addRow("Extra Options:", self.edit_extra_opts)

        layout.addWidget(opt_group)

        # ── Test Connection ───────────────────────────────────────────────────
        test_row = QHBoxLayout()
        self.btn_test = QPushButton("🔌 Test Connection")
        self.btn_test.setProperty("class", "primary")
        self.btn_test.clicked.connect(self._on_test_clicked)
        self.lbl_test_result = QLabel("")
        test_row.addWidget(self.btn_test)
        test_row.addWidget(self.lbl_test_result, 1)
        layout.addLayout(test_row)

        layout.addStretch()

        # Connect all fields to emit changes
        for widget in (
            self.edit_host, self.edit_user, self.edit_remote_path,
            self.edit_password, self.edit_key_path, self.edit_key_passphrase,
            self.edit_extra_opts,
        ):
            widget.textChanged.connect(self._on_field_changed)
        self.spin_port.valueChanged.connect(self._on_field_changed)
        self.spin_bwlimit.valueChanged.connect(self._on_field_changed)
        self.check_compress.toggled.connect(self._on_field_changed)
        self.radio_password.toggled.connect(self._on_field_changed)
        self.radio_key.toggled.connect(self._on_field_changed)

    # ── Profile Management ─────────────────────────────────────────────────────
    def _load_profile_list(self):
        self._loading = True
        current = self.combo_profiles.currentText()
        self.combo_profiles.clear()
        self.combo_profiles.addItem("— New Profile —")
        for name in self.profile_manager.names():
            self.combo_profiles.addItem(name)
        idx = self.combo_profiles.findText(current)
        if idx >= 0:
            self.combo_profiles.setCurrentIndex(idx)
        self._loading = False

    def _on_profile_selected(self, name: str):
        if self._loading or name == "— New Profile —":
            return
        profile = self.profile_manager.get(name)
        self._populate_from_profile(profile)

    def _populate_from_profile(self, profile: SSHProfile):
        self._loading = True
        self.edit_host.setText(profile.host)
        self.spin_port.setValue(profile.port)
        self.edit_user.setText(profile.username)
        self.edit_remote_path.setText(profile.remote_path)
        if profile.auth_method == "key":
            self.radio_key.setChecked(True)
            self.edit_key_path.setText(profile.key_path)
        else:
            self.radio_password.setChecked(True)
        self.check_compress.setChecked(profile.use_compression)
        self.spin_bwlimit.setValue(profile.bandwidth_limit)
        self.edit_extra_opts.setText(profile.extra_rsync_opts)
        self._loading = False
        self.profile_changed.emit(self.get_profile())

    def _save_profile(self):
        from PyQt5.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "Save Profile", "Profile name:",
            text=self.combo_profiles.currentText()
                 if self.combo_profiles.currentIndex() > 0 else ""
        )
        if ok and name.strip():
            profile = self.get_profile()
            profile.name = name.strip()
            self.profile_manager.add_or_update(profile)
            self._load_profile_list()
            idx = self.combo_profiles.findText(profile.name)
            if idx >= 0:
                self.combo_profiles.setCurrentIndex(idx)

    def _delete_profile(self):
        name = self.combo_profiles.currentText()
        if self.combo_profiles.currentIndex() == 0:
            return
        from PyQt5.QtWidgets import QMessageBox
        reply = QMessageBox.question(
            self, "Delete Profile",
            f"Delete profile '{name}'?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.profile_manager.delete(name)
            self._load_profile_list()

    # ── Field Access ───────────────────────────────────────────────────────────
    def get_profile(self, name: str = "") -> SSHProfile:
        """Build an SSHProfile from current field values."""
        return SSHProfile(
            name=name or self.combo_profiles.currentText() or "Unnamed",
            host=self.edit_host.text().strip(),
            port=self.spin_port.value(),
            username=self.edit_user.text().strip(),
            remote_path=self.edit_remote_path.text().strip() or "/tmp/",
            auth_method="key" if self.radio_key.isChecked() else "password",
            password=self.edit_password.text(),
            key_path=self.edit_key_path.text().strip(),
            key_passphrase=self.edit_key_passphrase.text(),
            use_compression=self.check_compress.isChecked(),
            bandwidth_limit=self.spin_bwlimit.value(),
            extra_rsync_opts=self.edit_extra_opts.text().strip(),
        )

    # ── Signals ────────────────────────────────────────────────────────────────
    def _on_field_changed(self, *_):
        if not self._loading:
            self.profile_changed.emit(self.get_profile())

    def _on_test_clicked(self):
        self.lbl_test_result.setText("Testing…")
        self.lbl_test_result.setStyleSheet("color: #FF9800;")
        self.btn_test.setEnabled(False)
        self.test_requested.emit(self.get_profile())

    def set_test_result(self, success: bool, message: str):
        self.btn_test.setEnabled(True)
        if success:
            self.lbl_test_result.setText(f"✓ {message}")
            self.lbl_test_result.setStyleSheet("color: #4CAF50; font-weight: 600;")
        else:
            self.lbl_test_result.setText(f"✗ {message}")
            self.lbl_test_result.setStyleSheet("color: #CF6679; font-weight: 600;")

    # ── Key Browse ─────────────────────────────────────────────────────────────
    def _browse_key(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select SSH Private Key",
            str(__import__("pathlib").Path.home() / ".ssh"),
            "All Files (*)"
        )
        if path:
            self.edit_key_path.setText(path)
