"""
transfer/__init__.py - Transfer job model and queue management for RsyncGUI.
"""

import uuid
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional
from datetime import datetime


# ── Job Status Enum ────────────────────────────────────────────────────────────
class JobStatus(Enum):
    PENDING   = auto()   # Waiting in queue
    RUNNING   = auto()   # Actively transferring
    PAUSED    = auto()   # User-paused
    COMPLETED = auto()   # Finished successfully
    FAILED    = auto()   # Terminated with error
    CANCELLED = auto()   # User-cancelled


STATUS_LABELS = {
    JobStatus.PENDING:   "Pending",
    JobStatus.RUNNING:   "Running",
    JobStatus.PAUSED:    "Paused",
    JobStatus.COMPLETED: "Completed",
    JobStatus.FAILED:    "Failed",
    JobStatus.CANCELLED: "Cancelled",
}

STATUS_COLORS = {
    JobStatus.PENDING:   "#FF9800",
    JobStatus.RUNNING:   "#00BCD4",
    JobStatus.PAUSED:    "#9E9E9E",
    JobStatus.COMPLETED: "#4CAF50",
    JobStatus.FAILED:    "#CF6679",
    JobStatus.CANCELLED: "#757575",
}


# ── Transfer Progress ──────────────────────────────────────────────────────────
@dataclass
class TransferProgress:
    """Snapshot of transfer progress at a point in time."""
    bytes_transferred: int = 0
    total_bytes: int = 0
    percent: int = 0
    speed_bytes: float = 0.0       # bytes/sec
    eta_seconds: float = -1
    files_done: int = 0
    files_total: int = 0
    current_file: str = ""

    @property
    def is_complete(self) -> bool:
        return self.percent >= 100


# ── Transfer Job ───────────────────────────────────────────────────────────────
@dataclass
class TransferJob:
    """
    Represents a single rsync transfer job with all metadata.
    Jobs are placed in the TransferQueue and executed one at a time.
    """
    sources: list[str]
    profile_name: str
    job_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    status: JobStatus = JobStatus.PENDING
    progress: TransferProgress = field(default_factory=TransferProgress)
    conflict_mode: str = "ask"         # "ask" | "overwrite" | "skip" | "rename"
    resume: bool = True
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    error_message: str = ""
    log_lines: list[str] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        """Short human-readable job description."""
        count = len(self.sources)
        if count == 1:
            return f"{self.sources[0].split('/')[-1]}"
        return f"{count} items"

    @property
    def duration_seconds(self) -> float:
        if not self.started_at:
            return 0.0
        end = self.finished_at or datetime.now()
        return (end - self.started_at).total_seconds()

    def mark_started(self):
        self.status = JobStatus.RUNNING
        self.started_at = datetime.now()

    def mark_completed(self):
        self.status = JobStatus.COMPLETED
        self.finished_at = datetime.now()

    def mark_failed(self, reason: str = ""):
        self.status = JobStatus.FAILED
        self.finished_at = datetime.now()
        self.error_message = reason

    def mark_cancelled(self):
        self.status = JobStatus.CANCELLED
        self.finished_at = datetime.now()


# ── Transfer Queue ─────────────────────────────────────────────────────────────
class TransferQueue:
    """
    Simple FIFO queue for TransferJob objects.
    The worker processes jobs one at a time from the front.
    """

    def __init__(self):
        self._jobs: list[TransferJob] = []

    def enqueue(self, job: TransferJob):
        self._jobs.append(job)

    def peek_next(self) -> Optional[TransferJob]:
        """Return the next pending job without removing it."""
        for j in self._jobs:
            if j.status == JobStatus.PENDING:
                return j
        return None

    def get_by_id(self, job_id: str) -> Optional[TransferJob]:
        for j in self._jobs:
            if j.job_id == job_id:
                return j
        return None

    def remove(self, job_id: str):
        self._jobs = [j for j in self._jobs if j.job_id != job_id]

    def all_jobs(self) -> list[TransferJob]:
        return list(self._jobs)

    def pending_count(self) -> int:
        return sum(1 for j in self._jobs if j.status == JobStatus.PENDING)

    def clear_finished(self):
        self._jobs = [
            j for j in self._jobs
            if j.status not in (JobStatus.COMPLETED,
                                JobStatus.FAILED,
                                JobStatus.CANCELLED)
        ]

    def __len__(self):
        return len(self._jobs)
