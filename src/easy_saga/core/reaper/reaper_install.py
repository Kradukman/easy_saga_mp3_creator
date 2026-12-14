"""Reaper on this computer: where it keeps its settings, plugin lists, presets and Media Explorer databases (its
resource folder), whether it is installed, whether it runs, where its program usually is and how to open a project
with it (macOS, Windows, Linux)."""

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


def find_default_reaper_program(platform: str, home: Path, environment: dict[str, str]) -> Path:
    """Where Reaper's installer puts the program on this system (`sys.platform`): the app on macOS, `reaper.exe` in
    the programs folder on Windows, the folder of the Linux installer (in the home folder, else for every user)."""
    if platform == "darwin":
        return Path("/Applications/REAPER.app")
    if platform == "win32":
        programs_folder = Path(environment.get("ProgramFiles", "C:\\Program Files"))
        return programs_folder / "REAPER (x64)" / "reaper.exe"
    home_program = home / "opt" / "REAPER" / "reaper"
    return home_program if home_program.exists() else Path("/opt/REAPER/reaper")


def get_default_reaper_program() -> Path:
    """Where Reaper's program usually is on this computer (it may not be there: installed elsewhere, or not at all)."""
    return find_default_reaper_program(sys.platform, Path.home(), dict(os.environ))


def build_open_command(program: Path, project_path: Path, platform: str) -> tuple[str, list[str]]:
    """The command opening `project_path` with Reaper's `program`: on macOS an app is opened by `open -a`."""
    if platform == "darwin" and program.suffix == ".app":
        return "open", ["-a", str(program), str(project_path)]
    return str(program), [str(project_path)]


def is_reaper_running() -> bool | None:
    """Whether a Reaper process runs on this computer; None when it cannot be told (no process list command): the
    caller then acts as if it ran, never changing Reaper's settings under it."""
    if sys.platform == "win32":
        command = ["tasklist", "/FI", "IMAGENAME eq reaper.exe", "/NH"]
        # A program without a console (this app) would else flash a console window while the command runs.
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        command = ["pgrep", "-x", "REAPER" if sys.platform == "darwin" else "reaper"]
        creation_flags = 0
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            creationflags=creation_flags,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if sys.platform == "win32":
        return "reaper.exe" in completed.stdout.lower()
    return completed.returncode == 0
