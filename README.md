# RsyncGUI — rsync over SSH File Transfer Tool

A professional Linux desktop application for transferring files via `rsync` over SSH,
built with Python 3.10+ and PyQt5. Styled with a Material Design dark interface.

---

## Features

- **Drag-and-drop** or dialog-based source selection (files, folders, multiple items)
- **SSH key & password authentication** with saved connection profiles
- **Real-time progress** — speed, ETA, bytes transferred, file count
- **Transfer queue** — add multiple jobs; they run sequentially
- **Pause / Resume / Cancel** using SIGSTOP/SIGCONT on the rsync process
- **Conflict resolution** — per-transfer overwrite / skip choice
- **Desktop notifications** on transfer completion
- **Log panel** with colored output, auto-scroll, and file export
- **Settings dialog** for default conflict mode, bandwidth limit, notifications
- **Dark Material Design** stylesheet (teal/cyan accent)

---

## Prerequisites

### Python
Python 3.10 or newer is required.

```bash
python3 --version
```

### System Packages (Ubuntu/Debian)

```bash
sudo apt update
sudo apt install -y rsync sshpass python3-pip python3-venv
```

- **rsync** — the core transfer engine
- **sshpass** — non-interactive SSH password authentication (optional; not needed for key auth)

---

## Installation

### 1. Clone or extract the project

```bash
cd ~/
# or wherever you placed the rsync-gui folder
cd rsync-gui
```

### 2. Create a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

---

## Running the Application

```bash
# With virtualenv activated:
python main.py

# Or directly (if system PyQt5 is available):
python3 main.py
```

---

## Project Structure

```
rsync-gui/
├── main.py                  # Entry point — creates QApplication, loads stylesheet
├── requirements.txt
├── README.md
│
├── resources/
│   └── style.qss            # Full Material Design dark stylesheet
│
├── utils/
│   └── __init__.py          # Constants, logging, size/ETA formatting, rsync parser
│
├── ssh/
│   ├── __init__.py          # SSHProfile dataclass, SSHConnector, RsyncCommandBuilder
│   └── profiles.py          # Profile persistence (JSON, no plaintext passwords)
│
├── transfer/
│   └── __init__.py          # TransferJob, TransferProgress, TransferQueue, JobStatus
│
├── workers/
│   └── __init__.py          # RsyncWorker (QThread), SSHTestWorker
│
└── ui/
    ├── __init__.py
    ├── main_window.py       # QMainWindow — orchestrates all panels
    ├── source_panel.py      # Drag-drop + file/folder selection
    ├── ssh_panel.py         # SSH config form with profile management
    ├── progress_panel.py    # Progress bar + stat cards
    ├── log_panel.py         # Colored terminal-style log output
    ├── queue_panel.py       # Transfer queue table with status badges
    └── dialogs.py           # Conflict, Settings, About dialogs
```

---

## How It Works

1. **Add sources** — drag files/folders onto the drop zone or use the file picker buttons.
2. **Configure destination** — fill in host, port, username, remote path and choose auth method.
3. **Save profile** — optionally save the connection for reuse (passwords are session-only).
4. **Test connection** — click "Test Connection" to verify SSH access before transferring.
5. **Start transfer** — click "▶ Start Transfer"; the job is added to the queue.
6. **Monitor** — watch real-time progress in the Progress tab; view logs in the Log panel.
7. **Queue more** — additional jobs queue up and run sequentially.

### Authentication

| Method   | How it works                                          |
|----------|-------------------------------------------------------|
| Password | Uses `sshpass -p <pw> rsync ...` — requires sshpass   |
| SSH Key  | Uses `rsync -e "ssh -i <keyfile>"` — no sshpass needed |

### Pause / Resume

Pause sends `SIGSTOP` to the rsync process; Resume sends `SIGCONT`. This is instant
and doesn't lose progress thanks to rsync's `--partial` flag.

### Resuming Interrupted Transfers

The `--partial` flag is always included, so if a transfer is interrupted (network drop,
cancel), re-running the same job will skip already-transferred chunks.

---

## Configuration Files

All configuration is stored in `~/.config/rsync-gui/`:

| File            | Contents                                    |
|-----------------|---------------------------------------------|
| `profiles.json` | Saved SSH profiles (no passwords)           |
| `settings.json` | Application preferences                     |
| `history.json`  | Recent destination history                  |
| `logs/`         | Daily application log files                 |

---

## Troubleshooting

| Problem                         | Solution                                         |
|---------------------------------|--------------------------------------------------|
| `rsync: command not found`      | `sudo apt install rsync`                         |
| Password auth fails             | Install sshpass: `sudo apt install sshpass`      |
| Key auth fails                  | Check key path and permissions (`chmod 600`)     |
| Connection timeout              | Verify host/port are reachable from your network |
| PyQt5 import error              | Activate virtualenv: `source venv/bin/activate`  |
| Permission denied on remote     | Check username and remote path permissions       |

---

## Dependencies

| Package     | Purpose                          |
|-------------|----------------------------------|
| PyQt5       | GUI framework                    |
| paramiko    | SSH connectivity test & pre-flight |
| psutil      | (optional) process monitoring    |
| notify-py   | Desktop notifications            |
| cryptography| SSH key handling via paramiko    |
