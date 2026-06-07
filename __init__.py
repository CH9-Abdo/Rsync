"""
utils/__init__.py - Utility functions and constants for RsyncGUI
"""

import os
import re
import logging
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

# ── Application Constants ──────────────────────────────────────────────────────
APP_NAME = "RsyncGUI"
APP_VERSION = "1.0.0"
CONFIG_DIR = Path.home() / ".config" / "rsync-gui"
PROFILES_FILE = CONFIG_DIR / "profiles.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
HISTORY_FILE = CONFIG_DIR / "history.json"
LOGS_DIR = CONFIG_DIR / "logs"

# Ensure directories exist
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)


# ── Logger Setup ───────────────────────────────────────────────────────────────
def setup_logger(name: str = APP_NAME) -> logging.Logger:
    """Configure application-level logger with file and stream handlers."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    if not logger.handlers:
        # File handler — rotates daily
        log_file = LOGS_DIR / f"{datetime.now().strftime('%Y-%m-%d')}.log"
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(logging.DEBUG)

        # Console handler
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)

        fmt = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
        fh.setFormatter(fmt)
        ch.setFormatter(fmt)
        logger.addHandler(fh)
        logger.addHandler(ch)

    return logger


log = setup_logger()


# ── Size Formatting ────────────────────────────────────────────────────────────
def format_size(size_bytes: int) -> str:
    """Convert bytes into a human-readable string."""
    if size_bytes < 0:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size_bytes) < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def format_speed(bytes_per_sec: float) -> str:
    """Format transfer speed."""
    return f"{format_size(int(bytes_per_sec))}/s"


def format_eta(seconds: float) -> str:
    """Format remaining time."""
    if seconds < 0 or seconds > 86400 * 7:
        return "—"
    delta = timedelta(seconds=int(seconds))
    hours, remainder = divmod(delta.seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if delta.days > 0:
        return f"{delta.days}d {hours:02d}h"
    if hours > 0:
        return f"{hours:02d}h {minutes:02d}m"
    return f"{minutes:02d}m {secs:02d}s"


# ── rsync Output Parser ────────────────────────────────────────────────────────
# Example rsync --progress line:
#   1,048,576  50%    2.50MB/s    0:00:01 (xfer#1, to-check=3/4)
RSYNC_PROGRESS_RE = re.compile(
    r"([\d,]+)\s+(\d+)%\s+([\d.]+)(\w+)/s\s+(\d+:\d+:\d+)"
)
RSYNC_XFER_RE = re.compile(r"xfer#(\d+),\s+to-check=(\d+)/(\d+)")
RSYNC_CHECKSUM_RE = re.compile(r"to-check=(\d+)/(\d+)")


def parse_rsync_progress(line: str) -> Optional[dict]:
    """
    Parse a rsync --progress output line.
    Returns dict with keys: bytes_transferred, percent, speed_bytes, eta
    or None if line doesn't match.
    """
    match = RSYNC_PROGRESS_RE.search(line)
    if not match:
        return None

    bytes_str, percent, speed_val, speed_unit, eta_str = match.groups()
    bytes_transferred = int(bytes_str.replace(",", ""))
    percent = int(percent)

    # Convert speed to bytes/s
    speed_multipliers = {
        "B": 1, "kB": 1024, "MB": 1024**2, "GB": 1024**3,
        "k": 1024, "M": 1024**2, "G": 1024**3,
    }
    speed_bytes = float(speed_val) * speed_multipliers.get(speed_unit, 1)

    # Parse ETA string hh:mm:ss → seconds
    eta_parts = list(map(int, eta_str.split(":")))
    eta_seconds = eta_parts[0] * 3600 + eta_parts[1] * 60 + eta_parts[2]

    # Extract file count if present
    xfer_match = RSYNC_XFER_RE.search(line)
    files_done, files_total = 0, 0
    if xfer_match:
        files_done = int(xfer_match.group(1))
        remaining = int(xfer_match.group(2))
        files_total = int(xfer_match.group(3))
        files_done = files_total - remaining

    return {
        "bytes_transferred": bytes_transferred,
        "percent": percent,
        "speed_bytes": speed_bytes,
        "eta_seconds": eta_seconds,
        "files_done": files_done,
        "files_total": files_total,
    }


def parse_rsync_total(line: str) -> Optional[dict]:
    """
    Parse rsync summary line containing total size info.
    e.g.: 'Total file size: 102,400,000 bytes'
    """
    match = re.search(r"Total file size:\s+([\d,]+)\s+bytes", line)
    if match:
        return {"total_bytes": int(match.group(1).replace(",", ""))}
    return None


# ── Profile / Settings I/O ─────────────────────────────────────────────────────
def load_json(path: Path, default=None):
    """Load JSON from file, returning default if missing or corrupt."""
    try:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        log.warning(f"Failed to load {path}: {e}")
    return default if default is not None else {}


def save_json(path: Path, data) -> bool:
    """Save data as JSON to file."""
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except OSError as e:
        log.error(f"Failed to save {path}: {e}")
        return False


# ── History Management ─────────────────────────────────────────────────────────
MAX_HISTORY = 20


def load_history() -> list:
    return load_json(HISTORY_FILE, default=[])


def add_to_history(entry: dict):
    """Add a destination entry to recent history (max MAX_HISTORY items)."""
    history = load_history()
    # Remove duplicates
    history = [h for h in history if h.get("host") != entry.get("host")
                or h.get("username") != entry.get("username")
                or h.get("path") != entry.get("path")]
    history.insert(0, entry)
    history = history[:MAX_HISTORY]
    save_json(HISTORY_FILE, history)


# ── Desktop Notification ───────────────────────────────────────────────────────
def send_notification(title: str, message: str):
    """Send a desktop notification (non-blocking)."""
    try:
        import subprocess
        subprocess.Popen(
            ["notify-send", "--icon=network-transmit", title, message],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass  # Notifications are best-effort


# ── SSH Key Discovery ──────────────────────────────────────────────────────────
def find_ssh_keys() -> list:
    """Return a list of likely SSH private key paths."""
    ssh_dir = Path.home() / ".ssh"
    candidates = []
    if ssh_dir.exists():
        for name in ("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"):
            key = ssh_dir / name
            if key.exists():
                candidates.append(str(key))
    return candidates


# ── Path Helpers ───────────────────────────────────────────────────────────────
def expand_path(p: str) -> str:
    return str(Path(p).expanduser().resolve())


def is_readable(p: str) -> bool:
    return os.access(p, os.R_OK)
