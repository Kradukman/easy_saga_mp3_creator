"""The file to read for a Reaper project: the newest of the project and the copies Reaper keeps of it.

Reaper writes copies of a project beside it: `<name>.rpp-bak` (when it saves), and timestamped ones in its Backups
folder, `Backups/<name>-YYYY-MM-DD_HHMMSS.rpp-bak` (when it saves, or with its timed autosave, as the user set it in
Preferences ▸ Project). With autosave on, a copy holds the user's last moves before they save: the newest file is read,
the project itself when no copy is newer (never an older copy).
"""

from pathlib import Path

from easy_saga.core.common.file_writing import list_dated_copies

REAPER_BACKUPS_FOLDER = "Backups"
_REAPER_COPY_SUFFIX = ".rpp-bak"
_REAPER_COPY_DATE_FORMAT = "%Y-%m-%d_%H%M%S"


def list_project_copies(project_path: Path) -> list[Path]:
    """The copies Reaper keeps of the project: `<name>.rpp-bak` beside it, and its timestamped Backups copies."""
    beside = project_path.with_suffix(_REAPER_COPY_SUFFIX)
    dated = list_dated_copies(
        project_path.parent / REAPER_BACKUPS_FOLDER,
        f"{project_path.stem}-",
        _REAPER_COPY_DATE_FORMAT,
        _REAPER_COPY_SUFFIX,
    )
    return [*([beside] if beside.is_file() else []), *(copy_path for _moment, copy_path in dated)]


def find_newest_project_file(project_path: Path) -> Path:
    """The newest of the project and its copies (by when they were written); the project when it has no newer copy."""
    newest_path = project_path
    newest_time = project_path.stat().st_mtime if project_path.is_file() else float("-inf")
    for copy_path in list_project_copies(project_path):
        try:
            copy_time = copy_path.stat().st_mtime
        except OSError:
            continue
        if copy_time > newest_time:
            newest_path, newest_time = copy_path, copy_time
    return newest_path
