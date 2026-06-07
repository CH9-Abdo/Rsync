"""
ui/main_window.py - Main application window for RsyncGUI.
Orchestrates all panels, manages the transfer queue, and coordinates workers.
"""

import sys
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QPushButton, QLabel, QTabWidget, QStatusBar, QMenuBar,
    QAction, QMessageBox, QFrame, QGroupBox
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QIcon

from ssh import SSHProfile
from ssh.profiles import ProfileManager
from transfer import TransferJob, TransferQueue, TransferProgress, JobStatus
from workers import RsyncWorker, SSHTestWorker
from ui.source_panel import SourcePanel
from ui.ssh_panel import SSHPanel
from ui.progress_panel import ProgressPanel
from ui.log_panel import LogPanel
from ui.queue_panel import QueuePanel
from ui.dialogs import ConflictDialog, SettingsDialog, AboutDialog
from utils import log, add_to_history, APP_NAME, APP_VERSION


class MainWindow(QMainWindow):
    """
    Main window - parent of all panels.
    Manages the transfer queue lifecycle and worker threads.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — rsync over SSH")
        self.setMinimumSize(1100, 720)
        self.resize(1280, 820)

        # Core state
        self.profile_manager = ProfileManager()
        self.transfer_queue  = TransferQueue()
        self._current_worker: RsyncWorker | None = None
        self._current_profile: SSHProfile = SSHProfile()
        self._test_worker: SSHTestWorker | None = None
        self._settings = SettingsDialog.get_settings()

        self._build_menu()
        self._build_ui()
        self._build_status_bar()
        self._set_controls_state("idle")

        # Poll queue every 500ms to start next pending job
        self._queue_timer = QTimer(self)
        self._queue_timer.timeout.connect(self._check_queue)
        self._queue_timer.start(500)

        log.info(f"{APP_NAME} {APP_VERSION} started.")

    # ══════════════════════════════════════════════════════════════════════════
    # UI Construction
    # ══════════════════════════════════════════════════════════════════════════

    def _build_menu(self):
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("&File")
        act_settings = QAction("⚙  Settings…", self)
        act_settings.setShortcut("Ctrl+,")
        act_settings.triggered.connect(self._open_settings)
        file_menu.addAction(act_settings)
        file_menu.addSeparator()
        act_quit = QAction("Quit", self)
        act_quit.setShortcut("Ctrl+Q")
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        # Transfer menu
        xfer_menu = menubar.addMenu("&Transfer")
        self.act_start = QAction("▶  Start Transfer", self)
        self.act_start.setShortcut("Ctrl+Return")
        self.act_start.triggered.connect(self._start_transfer)
        xfer_menu.addAction(self.act_start)

        self.act_pause = QAction("⏸  Pause", self)
        self.act_pause.triggered.connect(self._pause_transfer)
        xfer_menu.addAction(self.act_pause)

        self.act_resume = QAction("▶  Resume", self)
        self.act_resume.triggered.connect(self._resume_transfer)
        xfer_menu.addAction(self.act_resume)

        self.act_cancel = QAction("✕  Cancel", self)
        self.act_cancel.setShortcut("Ctrl+.")
        self.act_cancel.triggered.connect(self._cancel_transfer)
        xfer_menu.addAction(self.act_cancel)

        # Help menu
        help_menu = menubar.addMenu("&Help")
        act_about = QAction("About…", self)
        act_about.triggered.connect(lambda: AboutDialog(self).exec_())
        help_menu.addAction(act_about)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 8, 12, 8)
        root.setSpacing(10)

        # ── Top control bar ───────────────────────────────────────────────────
        ctrl_bar = self._build_control_bar()
        root.addLayout(ctrl_bar)

        # ── Main splitter: left config | right content ────────────────────────
        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setHandleWidth(6)

        # Left panel: Source + SSH config
        left_panel = self._build_left_panel()
        main_splitter.addWidget(left_panel)

        # Right panel: tabs (Progress + Queue) + Log
        right_panel = self._build_right_panel()
        main_splitter.addWidget(right_panel)

        main_splitter.setSizes([440, 780])
        main_splitter.setStretchFactor(0, 0)
        main_splitter.setStretchFactor(1, 1)

        root.addWidget(main_splitter, 1)

    def _build_control_bar(self) -> QHBoxLayout:
        """Top action bar with primary transfer control buttons."""
        bar = QHBoxLayout()
        bar.setSpacing(8)

        # App title badge
        title = QLabel(f"📡 {APP_NAME}")
        title.setStyleSheet(
            "color: #00BCD4; font-size: 18px; font-weight: 700; "
            "letter-spacing: 1px;"
        )
        bar.addWidget(title)

        ver = QLabel(f"v{APP_VERSION}")
        ver.setStyleSheet("color: #555; font-size: 11px;")
        bar.addWidget(ver)

        bar.addStretch()

        self.btn_start = QPushButton("▶  Start Transfer")
        self.btn_start.setProperty("class", "primary")
        self.btn_start.setMinimumWidth(150)
        self.btn_start.setMinimumHeight(40)
        self.btn_start.clicked.connect(self._start_transfer)
        bar.addWidget(self.btn_start)

        self.btn_pause = QPushButton("⏸  Pause")
        self.btn_pause.setMinimumHeight(40)
        self.btn_pause.clicked.connect(self._pause_transfer)
        bar.addWidget(self.btn_pause)

        self.btn_resume = QPushButton("▶  Resume")
        self.btn_resume.setMinimumHeight(40)
        self.btn_resume.clicked.connect(self._resume_transfer)
        bar.addWidget(self.btn_resume)

        self.btn_cancel = QPushButton("✕  Cancel")
        self.btn_cancel.setProperty("class", "danger")
        self.btn_cancel.setMinimumHeight(40)
        self.btn_cancel.clicked.connect(self._cancel_transfer)
        bar.addWidget(self.btn_cancel)

        btn_settings = QPushButton("⚙")
        btn_settings.setToolTip("Settings")
        btn_settings.setMinimumHeight(40)
        btn_settings.setMinimumWidth(40)
        btn_settings.clicked.connect(self._open_settings)
        bar.addWidget(btn_settings)

        return bar

    def _build_left_panel(self) -> QWidget:
        """Left side: source + ssh configuration stacked vertically."""
        panel = QWidget()
        panel.setFixedWidth(440)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(10)

        # Source panel
        src_frame = QFrame()
        src_frame.setProperty("class", "card")
        src_inner = QVBoxLayout(src_frame)
        src_inner.setContentsMargins(12, 12, 12, 12)
        self.source_panel = SourcePanel()
        self.source_panel.sources_changed.connect(self._on_sources_changed)
        src_inner.addWidget(self.source_panel)
        layout.addWidget(src_frame)

        # SSH panel
        ssh_frame = QFrame()
        ssh_frame.setProperty("class", "card")
        ssh_inner = QVBoxLayout(ssh_frame)
        ssh_inner.setContentsMargins(12, 12, 12, 12)
        self.ssh_panel = SSHPanel(self.profile_manager)
        self.ssh_panel.profile_changed.connect(self._on_profile_changed)
        self.ssh_panel.test_requested.connect(self._test_connection)
        ssh_inner.addWidget(self.ssh_panel)
        layout.addWidget(ssh_frame, 1)

        return panel

    def _build_right_panel(self) -> QWidget:
        """Right side: progress/queue tabs above log panel."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(10)

        # Vertical splitter: top tabs | bottom log
        v_splitter = QSplitter(Qt.Vertical)
        v_splitter.setHandleWidth(6)

        # Tabs: Progress | Queue
        self.tabs = QTabWidget()

        # Progress tab
        prog_widget = QWidget()
        prog_layout = QVBoxLayout(prog_widget)
        prog_layout.setContentsMargins(10, 10, 10, 10)
        self.progress_panel = ProgressPanel()
        prog_layout.addWidget(self.progress_panel)
        prog_layout.addStretch()
        self.tabs.addTab(prog_widget, "📊  Progress")

        # Queue tab
        queue_widget = QWidget()
        queue_layout = QVBoxLayout(queue_widget)
        queue_layout.setContentsMargins(10, 10, 10, 10)
        self.queue_panel = QueuePanel()
        self.queue_panel.remove_job.connect(self._on_remove_job)
        self.queue_panel.retry_job.connect(self._on_retry_job)
        queue_layout.addWidget(self.queue_panel)
        self.tabs.addTab(queue_widget, "📋  Queue")

        v_splitter.addWidget(self.tabs)

        # Log panel
        log_widget = QWidget()
        log_layout = QVBoxLayout(log_widget)
        log_layout.setContentsMargins(10, 10, 10, 10)
        self.log_panel = LogPanel()
        log_layout.addWidget(self.log_panel)
        v_splitter.addWidget(log_widget)

        v_splitter.setSizes([400, 280])
        layout.addWidget(v_splitter, 1)

        return panel

    def _build_status_bar(self):
        self.statusBar().showMessage("Ready — no active transfer")

    # ══════════════════════════════════════════════════════════════════════════
    # Transfer Control
    # ══════════════════════════════════════════════════════════════════════════

    def _start_transfer(self):
        """Validate inputs and enqueue a new transfer job."""
        sources = self.source_panel.get_sources()
        if not sources:
            QMessageBox.warning(self, "No Sources",
                                "Please add at least one file or folder to transfer.")
            return

        profile = self._current_profile
        if not profile.host:
            QMessageBox.warning(self, "No Host",
                                "Please enter a remote host address.")
            return
        if not profile.username:
            QMessageBox.warning(self, "No Username",
                                "Please enter a username.")
            return

        # Determine conflict mode from settings
        conflict_mode = self._settings.get("default_conflict", "ask")
        resume = self._settings.get("resume_by_default", True)

        job = TransferJob(
            sources=sources,
            profile_name=profile.name,
            conflict_mode=conflict_mode,
            resume=resume,
        )
        self.transfer_queue.enqueue(job)
        self.queue_panel.add_job(job)
        self.tabs.setCurrentIndex(1)  # Switch to Queue tab

        self.log_panel.append_separator("New Job Queued")
        self.log_panel.append(
            f"Job queued: {job.display_name} → {profile.host}:{profile.remote_path}",
            level="info"
        )
        self.statusBar().showMessage(
            f"Job queued: {job.display_name}  |  "
            f"Queue: {self.transfer_queue.pending_count()} pending"
        )
        add_to_history({
            "host": profile.host,
            "port": profile.port,
            "username": profile.username,
            "path": profile.remote_path,
        })

    def _pause_transfer(self):
        if self._current_worker:
            self._current_worker.pause()
            self._set_controls_state("paused")
            self.statusBar().showMessage("Transfer paused")

    def _resume_transfer(self):
        if self._current_worker:
            self._current_worker.resume()
            self._set_controls_state("running")
            self.statusBar().showMessage("Transfer resumed")

    def _cancel_transfer(self):
        if self._current_worker:
            reply = QMessageBox.question(
                self, "Cancel Transfer",
                "Are you sure you want to cancel the current transfer?",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                self._current_worker.cancel()

    # ══════════════════════════════════════════════════════════════════════════
    # Queue Processing
    # ══════════════════════════════════════════════════════════════════════════

    def _check_queue(self):
        """Called by timer — start the next pending job if worker is free."""
        if self._current_worker is not None and self._current_worker.isRunning():
            return  # Already busy

        next_job = self.transfer_queue.peek_next()
        if next_job is None:
            return

        self._run_job(next_job)

    def _run_job(self, job: TransferJob):
        """Launch a RsyncWorker for the given job."""
        # Get fresh profile (passwords are session-only)
        profile = self._current_profile

        worker = RsyncWorker(job, profile)
        worker.progress_updated.connect(self._on_progress)
        worker.log_line.connect(self._on_log_line)
        worker.job_finished.connect(self._on_job_finished)

        self._current_worker = worker
        self.tabs.setCurrentIndex(0)  # Show progress tab

        self.log_panel.append_separator(f"Starting: {job.display_name}")
        self.log_panel.append_command(
            " ".join(
                __import__("ssh").RsyncCommandBuilder(profile).full_command(job.sources)
            )
        )

        self._set_controls_state("running")
        self.progress_panel.reset()
        self.statusBar().showMessage(f"Transferring: {job.display_name}")
        worker.start()

    def _on_job_finished(self, job: TransferJob):
        """Called when a worker thread completes (any outcome)."""
        self.queue_panel.update_job(job)

        if job.status == JobStatus.COMPLETED:
            self.progress_panel.update_progress(
                __import__("transfer").TransferProgress(percent=100)
            )
            self.progress_panel.set_status_text("✓ Transfer complete")
            self.statusBar().showMessage(
                f"✓ Completed: {job.display_name}  |  "
                f"Duration: {job.duration_seconds:.1f}s"
            )
        elif job.status == JobStatus.FAILED:
            self.progress_panel.set_status_text(f"✗ Failed: {job.error_message}")
            self.statusBar().showMessage(f"✗ Failed: {job.error_message}")
        elif job.status == JobStatus.CANCELLED:
            self.progress_panel.set_status_text("Transfer cancelled")
            self.statusBar().showMessage("Transfer cancelled")

        self._current_worker = None
        self._set_controls_state("idle")

    # ══════════════════════════════════════════════════════════════════════════
    # Signal Handlers
    # ══════════════════════════════════════════════════════════════════════════

    def _on_progress(self, progress: TransferProgress):
        self.progress_panel.update_progress(progress)
        if self._current_worker:
            self.queue_panel.update_job(self._current_worker.job)

    def _on_log_line(self, text: str, level: str):
        self.log_panel.append(text, level)

    def _on_sources_changed(self, sources: list):
        count = len(sources)
        self.statusBar().showMessage(
            f"{count} source item{'s' if count != 1 else ''} selected"
            if count else "No sources selected"
        )

    def _on_profile_changed(self, profile: SSHProfile):
        self._current_profile = profile

    def _on_remove_job(self, job_id: str):
        self.transfer_queue.remove(job_id)

    def _on_retry_job(self, job_id: str):
        job = self.transfer_queue.get_by_id(job_id)
        if job:
            job.status = __import__("transfer").JobStatus.PENDING
            job.error_message = ""
            self.queue_panel.update_job(job)

    # ══════════════════════════════════════════════════════════════════════════
    # SSH Test
    # ══════════════════════════════════════════════════════════════════════════

    def _test_connection(self, profile: SSHProfile):
        """Launch SSH connectivity test in a worker thread."""
        self._current_profile = profile
        if self._test_worker and self._test_worker.isRunning():
            return
        self._test_worker = SSHTestWorker(profile)
        self._test_worker.result_ready.connect(self._on_test_result)
        self.log_panel.append(
            f"Testing SSH connection to {profile.host}:{profile.port}…", "info"
        )
        self._test_worker.start()

    def _on_test_result(self, success: bool, message: str):
        self.ssh_panel.set_test_result(success, message)
        level = "success" if success else "error"
        self.log_panel.append(f"SSH test: {message}", level)

    # ══════════════════════════════════════════════════════════════════════════
    # Settings
    # ══════════════════════════════════════════════════════════════════════════

    def _open_settings(self):
        dlg = SettingsDialog(self)
        if dlg.exec_():
            self._settings = SettingsDialog.get_settings()
            self.log_panel.append("Settings saved.", "info")

    # ══════════════════════════════════════════════════════════════════════════
    # Button State Machine
    # ══════════════════════════════════════════════════════════════════════════

    def _set_controls_state(self, state: str):
        """
        state: "idle" | "running" | "paused"
        """
        is_idle    = state == "idle"
        is_running = state == "running"
        is_paused  = state == "paused"

        self.btn_start.setEnabled(is_idle)
        self.btn_pause.setEnabled(is_running)
        self.btn_resume.setEnabled(is_paused)
        self.btn_cancel.setEnabled(is_running or is_paused)

        self.act_start.setEnabled(is_idle)
        self.act_pause.setEnabled(is_running)
        self.act_resume.setEnabled(is_paused)
        self.act_cancel.setEnabled(is_running or is_paused)

    # ══════════════════════════════════════════════════════════════════════════
    # Close Event
    # ══════════════════════════════════════════════════════════════════════════

    def closeEvent(self, event):
        if self._current_worker and self._current_worker.isRunning():
            reply = QMessageBox.question(
                self, "Transfer in Progress",
                "A transfer is currently running.\n"
                "Do you want to cancel it and exit?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply == QMessageBox.No:
                event.ignore()
                return
            self._current_worker.cancel()
            self._current_worker.wait(3000)

        self._queue_timer.stop()
        log.info("Application closed.")
        event.accept()
