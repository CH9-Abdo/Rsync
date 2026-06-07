"""
ssh/__init__.py - SSH connection management and validation for RsyncGUI.
Uses paramiko to verify connectivity before launching rsync processes.
"""

import socket
import paramiko
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional
from utils import log


# ── SSH Profile Dataclass ──────────────────────────────────────────────────────
@dataclass
class SSHProfile:
    """Holds all connection parameters for a remote SSH/rsync target."""
    name: str = "New Profile"
    host: str = ""
    port: int = 22
    username: str = ""
    remote_path: str = "/tmp/"
    auth_method: str = "password"   # "password" | "key"
    password: str = ""
    key_path: str = ""
    key_passphrase: str = ""
    use_compression: bool = True
    bandwidth_limit: int = 0        # KB/s, 0 = unlimited
    extra_rsync_opts: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        # Never persist plaintext passwords
        d["password"] = ""
        d["key_passphrase"] = ""
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "SSHProfile":
        fields = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**fields)

    def display_name(self) -> str:
        return f"{self.username}@{self.host}:{self.port} → {self.remote_path}"


# ── SSH Connector ──────────────────────────────────────────────────────────────
class SSHConnector:
    """
    Validates SSH credentials and runs remote commands using paramiko.
    Used for pre-flight checks before spawning rsync.
    """

    TIMEOUT = 10  # seconds

    def __init__(self, profile: SSHProfile):
        self.profile = profile
        self._client: Optional[paramiko.SSHClient] = None

    # ── Connection ────────────────────────────────────────────────────────────
    def connect(self) -> tuple[bool, str]:
        """
        Attempt to open an SSH connection.
        Returns (success: bool, message: str).
        """
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        try:
            kwargs = dict(
                hostname=self.profile.host,
                port=self.profile.port,
                username=self.profile.username,
                timeout=self.TIMEOUT,
                allow_agent=True,
                look_for_keys=True,
            )

            if self.profile.auth_method == "key" and self.profile.key_path:
                pkey = self._load_private_key(self.profile.key_path,
                                              self.profile.key_passphrase)
                if pkey is None:
                    return False, "Failed to load SSH private key."
                kwargs["pkey"] = pkey
                kwargs["look_for_keys"] = False
                kwargs["allow_agent"] = False
            elif self.profile.auth_method == "password" and self.profile.password:
                kwargs["password"] = self.profile.password
                kwargs["look_for_keys"] = False
                kwargs["allow_agent"] = False

            client.connect(**kwargs)
            self._client = client
            log.info(f"SSH connected to {self.profile.host}:{self.profile.port}")
            return True, "Connection successful."

        except paramiko.AuthenticationException:
            return False, "Authentication failed. Check username/password or key."
        except paramiko.SSHException as e:
            return False, f"SSH error: {e}"
        except socket.timeout:
            return False, f"Connection timed out after {self.TIMEOUT}s."
        except socket.gaierror as e:
            return False, f"Host resolution failed: {e}"
        except OSError as e:
            return False, f"Network error: {e}"

    def disconnect(self):
        if self._client:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None

    @property
    def is_connected(self) -> bool:
        if not self._client:
            return False
        transport = self._client.get_transport()
        return transport is not None and transport.is_active()

    # ── Remote Operations ─────────────────────────────────────────────────────
    def run_command(self, cmd: str) -> tuple[int, str, str]:
        """Execute a shell command on the remote host. Returns (exit_code, stdout, stderr)."""
        if not self.is_connected:
            return -1, "", "Not connected"
        try:
            _, stdout, stderr = self._client.exec_command(cmd, timeout=30)
            exit_code = stdout.channel.recv_exit_status()
            return exit_code, stdout.read().decode(), stderr.read().decode()
        except Exception as e:
            return -1, "", str(e)

    def ensure_remote_path(self) -> tuple[bool, str]:
        """Create the remote destination directory if it doesn't exist."""
        code, _, err = self.run_command(
            f"mkdir -p '{self.profile.remote_path}' 2>&1"
        )
        if code != 0:
            return False, f"Cannot create remote path: {err.strip()}"
        return True, "Remote path ready."

    def check_remote_file_exists(self, filename: str) -> bool:
        """Check if a file exists in the remote destination path."""
        remote_file = f"{self.profile.remote_path.rstrip('/')}/{filename}"
        code, _, _ = self.run_command(f"test -e '{remote_file}'")
        return code == 0

    # ── Key Loading ───────────────────────────────────────────────────────────
    @staticmethod
    def _load_private_key(key_path: str,
                          passphrase: str = "") -> Optional[paramiko.PKey]:
        """Try all key types to load a private key file."""
        pw = passphrase if passphrase else None
        for cls in (paramiko.Ed25519Key, paramiko.RSAKey,
                    paramiko.ECDSAKey, paramiko.DSSKey):
            try:
                return cls.from_private_key_file(key_path, password=pw)
            except paramiko.PasswordRequiredException:
                log.error("Key requires passphrase but none provided.")
                return None
            except (paramiko.SSHException, Exception):
                continue
        return None


# ── rsync SSH Command Builder ──────────────────────────────────────────────────
class RsyncCommandBuilder:
    """
    Builds rsync command-line arguments for a given transfer job.
    Keeps all rsync logic in one place for easy testing and maintenance.
    """

    def __init__(self, profile: SSHProfile):
        self.profile = profile

    def build(
        self,
        sources: list[str],
        conflict_mode: str = "ask",  # "overwrite" | "skip" | "ask"
        resume: bool = True,
        dry_run: bool = False,
        extra_opts: list[str] = None,
    ) -> list[str]:
        """
        Build the full rsync command as a list of arguments.
        rsync handles its own SSH session using the -e flag.
        """
        p = self.profile
        cmd = ["rsync"]

        # Core flags: archive, verbose, human-readable sizes, progress
        cmd += ["-avh", "--progress", "--stats"]

        # Resume partially transferred files
        if resume:
            cmd.append("--partial")

        # Compression
        if p.use_compression:
            cmd.append("--compress")

        # Bandwidth limit (KB/s)
        if p.bandwidth_limit > 0:
            cmd.append(f"--bwlimit={p.bandwidth_limit}")

        # Conflict / overwrite handling
        if conflict_mode == "skip":
            cmd.append("--ignore-existing")
        elif conflict_mode == "overwrite":
            cmd.append("--checksum")  # Force re-transfer

        # Dry run (simulation)
        if dry_run:
            cmd.append("--dry-run")

        # Build SSH -e option
        ssh_opts = ["-o", "StrictHostKeyChecking=no",
                    "-o", "ConnectTimeout=10",
                    "-p", str(p.port)]
        if p.auth_method == "key" and p.key_path:
            ssh_opts += ["-i", p.key_path]
        cmd.append(f"-e")
        cmd.append("ssh " + " ".join(ssh_opts))

        # Extra user-defined rsync options
        if p.extra_rsync_opts:
            cmd += p.extra_rsync_opts.split()
        if extra_opts:
            cmd += extra_opts

        # Source files/folders
        cmd += sources

        # Destination: user@host:/path/
        remote_path = p.remote_path.rstrip("/") + "/"
        cmd.append(f"{p.username}@{p.host}:{remote_path}")

        return cmd

    def build_sshpass_prefix(self) -> list[str]:
        """
        If password auth is used, prepend sshpass so rsync can authenticate
        non-interactively. Requires sshpass installed on the system.
        """
        if self.profile.auth_method == "password" and self.profile.password:
            return ["sshpass", "-p", self.profile.password]
        return []

    def full_command(self, sources: list[str], **kwargs) -> list[str]:
        """Return the complete command including sshpass prefix if needed."""
        prefix = self.build_sshpass_prefix()
        rsync_cmd = self.build(sources, **kwargs)
        return prefix + rsync_cmd
