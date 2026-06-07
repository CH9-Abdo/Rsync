"""
ui/queue_panel.py - Transfer queue management panel.
Shows all queued, running, and completed jobs with status and controls.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QHeaderView, QPushButton, QAbstractItemView,
    QProgressBar, QFrame
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont

from transfer import TransferJob, JobStatus, STATUS_LABELS, STATUS_COLORS
from utils import format_size, format_eta


class QueuePanel(QWidget):
    """
    Displays the transfer queue as a table.
    Each row represents a TransferJob with: name, status, progress, profile.

    Emits:
        remove_job(job_id: str)    – user clicked Remove on a job
        retry_job(job_id: str)     – user clicked Retry on a failed job
    """
    remove_job = pyqtSignal(str)   # job_id
    retry_job  = pyqtSignal(str)   # job_id

    COLUMNS = ["Job", "Profile", "Status", "Progress", "Size", "Actions"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._job_rows: dict[str, int] = {}  # job_id → row index
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Header row
        hdr_row = QHBoxLayout()
        hdr = QLabel("TRANSFER QUEUE")
        hdr.setProperty("class", "stat-label")
        hdr_row.addWidget(hdr)
        hdr_row.addStretch()

        self.lbl_count = QLabel("0 jobs")
        self.lbl_count.setProperty("class", "subheading")
        hdr_row.addWidget(self.lbl_count)

        self.btn_clear_done = QPushButton("Clear Finished")
        self.btn_clear_done.clicked.connect(self._clear_finished)
        hdr_row.addWidget(self.btn_clear_done)

        layout.addLayout(hdr_row)

        # Table
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)

        hdr_view = self.table.horizontalHeader()
        hdr_view.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr_view.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr_view.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr_view.setSectionResizeMode(3, QHeaderView.Fixed)
        hdr_view.resizeSection(3, 150)
        hdr_view.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        hdr_view.setSectionResizeMode(5, QHeaderView.Fixed)
        hdr_view.resizeSection(5, 140)

        layout.addWidget(self.table, 1)

    # ── Public API ─────────────────────────────────────────────────────────────
    def add_job(self, job: TransferJob):
        """Add a new job row to the table."""
        row = self.table.rowCount()
        self.table.insertRow(row)
        self._job_rows[job.job_id] = row
        self.table.setRowHeight(row, 48)

        # Col 0: Job name
        name_item = QTableWidgetItem(job.display_name)
        name_item.setData(Qt.UserRole, job.job_id)
        name_item.setFont(QFont("", 11, QFont.Medium))
        self.table.setItem(row, 0, name_item)

        # Col 1: Profile
        self.table.setItem(row, 1, QTableWidgetItem(job.profile_name))

        # Col 2: Status badge
        self._set_status_cell(row, job.status)

        # Col 3: Progress bar
        prog = QProgressBar()
        prog.setRange(0, 100)
        prog.setValue(0)
        prog.setFixedHeight(10)
        prog.setProperty("class", "mini")
        self.table.setCellWidget(row, 3, prog)

        # Col 4: Size
        self.table.setItem(row, 4, QTableWidgetItem("—"))

        # Col 5: Action buttons
        self._set_action_buttons(row, job)

        self._update_count()

    def update_job(self, job: TransferJob):
        """Refresh a job's row with the latest status/progress."""
        row = self._job_rows.get(job.job_id)
        if row is None:
            return

        self._set_status_cell(row, job.status)

        prog_widget = self.table.cellWidget(row, 3)
        if isinstance(prog_widget, QProgressBar):
            prog_widget.setValue(job.progress.percent)

        if job.progress.total_bytes > 0:
            size_text = (
                f"{format_size(job.progress.bytes_transferred)} / "
                f"{format_size(job.progress.total_bytes)}"
            )
            self.table.item(row, 4).setText(size_text)

        # Refresh action buttons for terminal states
        if job.status in (JobStatus.COMPLETED, JobStatus.FAILED,
                          JobStatus.CANCELLED):
            self._set_action_buttons(row, job)

    def _set_status_cell(self, row: int, status: JobStatus):
        label = STATUS_LABELS.get(status, "?")
        color = STATUS_COLORS.get(status, "#9E9E9E")
        item = QTableWidgetItem(f"● {label}")
        item.setForeground(QColor(color))
        item.setFont(QFont("", 10, QFont.Medium))
        self.table.setItem(row, 2, item)

    def _set_action_buttons(self, row: int, job: TransferJob):
        """Create per-row action buttons."""
        container = QWidget()
        btn_row = QHBoxLayout(container)
        btn_row.setContentsMargins(4, 4, 4, 4)
        btn_row.setSpacing(4)

        if job.status == JobStatus.FAILED:
            btn_retry = QPushButton("↺ Retry")
            btn_retry.setProperty("class", "warning")
            btn_retry.setFixedHeight(28)
            btn_retry.clicked.connect(
                lambda _, jid=job.job_id: self.retry_job.emit(jid)
            )
            btn_row.addWidget(btn_retry)

        btn_remove = QPushButton("✕ Remove")
        btn_remove.setFixedHeight(28)
        btn_remove.clicked.connect(
            lambda _, jid=job.job_id: self._on_remove(jid)
        )
        btn_row.addWidget(btn_remove)

        self.table.setCellWidget(row, 5, container)

    def _on_remove(self, job_id: str):
        row = self._job_rows.get(job_id)
        if row is not None:
            self.table.removeRow(row)
            del self._job_rows[job_id]
            # Re-index remaining rows
            self._job_rows = {}
            for r in range(self.table.rowCount()):
                item = self.table.item(r, 0)
                if item:
                    jid = item.data(Qt.UserRole)
                    if jid:
                        self._job_rows[jid] = r
            self.remove_job.emit(job_id)
            self._update_count()

    def _clear_finished(self):
        """Remove all completed/failed/cancelled rows."""
        rows_to_remove = []
        for job_id, row in list(self._job_rows.items()):
            status_item = self.table.item(row, 2)
            if status_item:
                text = status_item.text()
                if any(s in text for s in ("Completed", "Failed", "Cancelled")):
                    rows_to_remove.append((row, job_id))

        for row, job_id in sorted(rows_to_remove, reverse=True):
            self.table.removeRow(row)
            if job_id in self._job_rows:
                del self._job_rows[job_id]

        # Re-index
        self._job_rows = {}
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item:
                jid = item.data(Qt.UserRole)
                if jid:
                    self._job_rows[jid] = r

        self._update_count()

    def _update_count(self):
        n = self.table.rowCount()
        self.lbl_count.setText(f"{n} job{'s' if n != 1 else ''}")
