"""
workers/__init__.py - QThread workers for non-blocking rsync execution.
Each TransferJob gets its own RsyncWorker that spawns and monitors a subprocess.
"""

import os
import re
import signal
import subprocess
from typing import Optional

from PyQt5.QtCore import QThread, pyqtSignal

from transfer import TransferJob, TransferProgress, JobStatus
from ssh import SSHConnector, RsyncCommandBuilder
from utils import parse_rsync_progress, parse_rsync_total, log, send_notification


# ── Rsync Worker Thread ────────────────────────────────────────────────────────
class RsyncWorker(QThread):
    """
    Runs a single TransferJob in a separate thread.

    Signals emitted (all thread-safe via Qt signal/slot mechanism):
        progress_updated  – emitted with latest TransferProgress snapshot
        log_line          – emitted with each line of rsync output
        job_finished      – emitted when job completes (success/failure/cancel)
        conflict_detected – emitted when a target file exists and mode == "ask"
    """

    progress_updated  = pyqtSignal(object)   # TransferProgress
    log_line          = pyqtSignal(str, str) # (text, level: "info"|"warn"|"error"|"debug")
    job_finished      = pyqtSignal(object)   # TransferJob
    conflict_detected = pyqtSignal(str)      # filename that already exists

    def __init__(self, job: TransferJob, profile, parent=None):
        super().__init__(parent)
        self.job = job
        self.profile = profile

        self._process: Optional[subprocess.Popen] = None
        self._paused = False
        self._cancelled = False
        self._conflict_response: Optional[str] = None   # set externally
        self._apply_to_all = False
        self._total_bytes: int = 0

    # ── Public Control API ─────────────────────────────────────────────────────
    def pause(self):
        """Send SIGSTOP to the rsync process."""
        self._paused = True
        if self._process and self._process.poll() is None:
            try:
                os.kill(self._process.pid, signal.SIGSTOP)
                self._emit_log("Transfer paused.", "info")
            except ProcessLookupError:
                pass

    def resume(self):
        """Send SIGCONT to the rsync process."""
        self._paused = False
        if self._process and self._process.poll() is None:
            try:
                os.kill(self._process.pid, signal.SIGCONT)
                self._emit_log("Transfer resumed.", "info")
            except ProcessLookupError:
                pass

    def cancel(self):
        """Terminate the rsync process immediately."""
        self._cancelled = True
        if self._process and self._process.poll() is None:
            try:
                self._process.terminate()
                self._process.wait(timeout=5)
            except Exception:
                try:
                    self._process.kill()
                except Exception:
                    pass
        self._emit_log("Transfer cancelled by user.", "warn")

    def set_conflict_response(self, response: str, apply_to_all: bool = False):
        """Called from GUI thread when user decides how to handle a conflict."""
        self._conflict_response = response
        self._apply_to_all = apply_to_all

    # ── QThread Entry Point ───────────────────────────────────────────────────
    def run(self):
        """Main thread function — validates SSH then runs rsync."""
        job = self.job
        job.mark_started()
        self._emit_log(f"Job [{job.job_id}] started: {job.display_name}", "info")

        # ── 1. SSH pre-flight check ─────────────────────────────────────────
        connector = SSHConnector(self.profile)
        ok, msg = connector.connect()
        if not ok:
            job.mark_failed(msg)
            self._emit_log(f"SSH connection failed: {msg}", "error")
            self.job_finished.emit(job)
            return

        self._emit_log(f"SSH connected to {self.profile.host}", "info")

        # Ensure remote directory exists
        ok, msg = connector.ensure_remote_path()
        if not ok:
            job.mark_failed(msg)
            self._emit_log(msg, "error")
            connector.disconnect()
            self.job_finished.emit(job)
            return

        connector.disconnect()

        # ── 2. Build rsync command ──────────────────────────────────────────
        builder = RsyncCommandBuilder(self.profile)
        cmd = builder.full_command(
            sources=job.sources,
            conflict_mode=job.conflict_mode,
            resume=job.resume,
        )
        self._emit_log("Command: " + " ".join(cmd), "debug")

        # ── 3. Spawn rsync subprocess ───────────────────────────────────────
        env = os.environ.copy()
        env["RSYNC_PASSWORD"] = self.profile.password or ""

        try:
            self._process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,           # Line-buffered
                env=env,
            )
        except FileNotFoundError as e:
            err = f"rsync not found: {e}. Install rsync and sshpass."
            job.mark_failed(err)
            self._emit_log(err, "error")
            self.job_finished.emit(job)
            return
        except Exception as e:
            job.mark_failed(str(e))
            self._emit_log(f"Failed to start rsync: {e}", "error")
            self.job_finished.emit(job)
            return

        # ── 4. Read and parse output line by line ──────────────────────────
        for raw_line in self._process.stdout:
            if self._cancelled:
                break

            line = raw_line.rstrip("\n")

            # Try to parse progress info
            prog_data = parse_rsync_progress(line)
            if prog_data:
                progress = TransferProgress(
                    bytes_transferred=prog_data["bytes_transferred"],
                    total_bytes=self._total_bytes,
                    percent=prog_data["percent"],
                    speed_bytes=prog_data["speed_bytes"],
                    eta_seconds=prog_data["eta_seconds"],
                    files_done=prog_data["files_done"],
                    files_total=prog_data["files_total"],
                )
                job.progress = progress
                self.progress_updated.emit(progress)
                continue  # Don't log raw progress lines

            # Parse total size from stats block
            total_data = parse_rsync_total(line)
            if total_data:
                self._total_bytes = total_data["total_bytes"]
                job.progress.total_bytes = self._total_bytes

            # Detect error/warning keywords
            level = "info"
            lo = line.lower()
            if any(w in lo for w in ("error", "failed", "refused", "denied")):
                level = "error"
            elif any(w in lo for w in ("warning", "skipping", "chown")):
                level = "warn"

            if line.strip():
                self._emit_log(line, level)
                job.log_lines.append(line)

        # ── 5. Wait for process and evaluate exit code ─────────────────────
        self._process.wait()
        exit_code = self._process.returncode

        if self._cancelled:
            job.mark_cancelled()
        elif exit_code == 0:
            job.mark_completed()
            job.progress.percent = 100
            self._emit_log(
                f"✓ Transfer complete: {job.display_name}", "info"
            )
            send_notification(
                "Transfer Complete",
                f"{job.display_name} → {self.profile.remote_path}"
            )
        else:
            msg = f"rsync exited with code {exit_code}"
            job.mark_failed(msg)
            self._emit_log(f"✗ {msg}", "error")
            send_notification("Transfer Failed", f"{job.display_name}: exit {exit_code}")

        self.job_finished.emit(job)

    # ── Internal Helpers ───────────────────────────────────────────────────────
    def _emit_log(self, text: str, level: str = "info"):
        """Emit log_line signal and write to application logger."""
        self.log_line.emit(text, level)
        getattr(log, level if level in ("debug", "info", "warning", "error") else "info")(text)


# ── SSH Test Worker ────────────────────────────────────────────────────────────
class SSHTestWorker(QThread):
    """
    Quick connectivity test used by the 'Test Connection' button.
    Emits result_ready(success: bool, message: str).
    """
    result_ready = pyqtSignal(bool, str)

    def __init__(self, profile, parent=None):
        super().__init__(parent)
        self.profile = profile

    def run(self):
        connector = SSHConnector(self.profile)
        ok, msg = connector.connect()
        if ok:
            connector.disconnect()
        self.result_ready.emit(ok, msg)
