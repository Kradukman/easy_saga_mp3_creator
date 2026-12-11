"""Reaper on this computer: where it keeps its settings, plugin lists, presets and Media Explorer databases (its
resource folder), whether it is installed, whether it runs."""

import os
import subprocess
import sys
from pathlib import Path


def find_reaper_resource_folder(platform: str, home: Path, environment: dict[str, str]) -> Path:
    """Where Reaper keeps its settings and plugin lists on this system (`sys.platform`, the home folder, the
    environment variables)."""
    if platform == "darwin":
        return home / "Library" / "Application Support" / "REAPER"
    if platform == "win32":
        return Path(environment.get("APPDATA", str(home / "AppData" / "Roaming"))) / "REAPER"
    return Path(environment.get("XDG_CONFIG_HOME", str(home / ".config"))) / "REAPER"


def get_reaper_resource_folder() -> Path:
    """Reaper's resource folder on this computer (it may not exist: Reaper not installed)."""
    return find_reaper_resource_folder(sys.platform, Path.home(), dict(os.environ))


def is_reaper_installed(resource_folder: Path) -> bool:
    """True when the folder is Reaper's resource folder (it holds `reaper.ini`)."""
    return (resource_folder / "reaper.ini").is_file()


def is_reaper_running() -> bool:
    """Whether a Reaper process runs on this computer (False when it cannot be told)."""
    if sys.platform == "win32":
        command = ["tasklist", "/FI", "IMAGENAME eq reaper.exe", "/NH"]
    else:
        command = ["pgrep", "-x", "REAPER" if sys.platform == "darwin" else "reaper"]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    if sys.platform == "win32":
        return "reaper.exe" in completed.stdout.lower()
    return completed.returncode == 0
