"""
ssh/profiles.py - Profile persistence: load, save, and manage SSH profiles.
"""

from pathlib import Path
from ssh import SSHProfile
from utils import load_json, save_json, PROFILES_FILE, log


class ProfileManager:
    """
    Persists SSH connection profiles to ~/.config/rsync-gui/profiles.json.
    Passwords and passphrases are NEVER saved to disk.
    """

    def __init__(self):
        self._profiles: dict[str, SSHProfile] = {}
        self.load()

    # ── Load / Save ───────────────────────────────────────────────────────────
    def load(self):
        data = load_json(PROFILES_FILE, default={})
        self._profiles = {}
        for name, pdata in data.items():
            try:
                self._profiles[name] = SSHProfile.from_dict(pdata)
            except Exception as e:
                log.warning(f"Skipping corrupt profile '{name}': {e}")

    def save(self):
        data = {name: p.to_dict() for name, p in self._profiles.items()}
        save_json(PROFILES_FILE, data)

    # ── CRUD ──────────────────────────────────────────────────────────────────
    def add_or_update(self, profile: SSHProfile):
        self._profiles[profile.name] = profile
        self.save()

    def delete(self, name: str):
        if name in self._profiles:
            del self._profiles[name]
            self.save()

    def get(self, name: str) -> SSHProfile:
        return self._profiles.get(name, SSHProfile(name=name))

    def names(self) -> list[str]:
        return list(self._profiles.keys())

    def all(self) -> list[SSHProfile]:
        return list(self._profiles.values())

    def __len__(self):
        return len(self._profiles)
