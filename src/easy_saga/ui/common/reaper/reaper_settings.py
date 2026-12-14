"""The settings about Reaper on this computer (QSettings `reaper/…`, Settings ▸ Reaper): its resource folder (where its
plugin lists and presets are), its program (Edit and Mix ▸ Open in Reaper opens projects with it), whether
Script ▸ Script follows its playhead and in which color (a change is told by `get_reaper_settings_notifier().changed`).
The OSC port is in `reaper_osc_listener.py`."""

from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal

from easy_saga.core.reaper.reaper_install import get_default_reaper_program, get_reaper_resource_folder
from easy_saga.ui.common.theme.active_theme import current_tokens

REAPER_RESOURCE_FOLDER_SETTING = "reaper/resource_folder"


def read_reaper_resource_folder() -> Path:
    """Reaper's resource folder: the one the user chose, else where Reaper keeps it on this system."""
    chosen_folder = QSettings().value(REAPER_RESOURCE_FOLDER_SETTING, "", str)
    if chosen_folder:
        return Path(chosen_folder)
    return get_reaper_resource_folder()


def save_reaper_resource_folder(folder: str) -> None:
    """Save Reaper's resource folder."""
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, folder)


REAPER_PROGRAM_SETTING = "reaper/program"


def read_reaper_program() -> Path:
    """Reaper's program: the one the user chose, else where its installer puts it on this system."""
    chosen_program = QSettings().value(REAPER_PROGRAM_SETTING, "", str)
    if chosen_program:
        return Path(chosen_program)
    return get_default_reaper_program()


def save_reaper_program(program: str) -> None:
    """Save Reaper's program (an app on macOS, reaper.exe on Windows, the reaper file on Linux)."""
    QSettings().setValue(REAPER_PROGRAM_SETTING, program)


REAPER_FOLLOW_PLAYHEAD_SETTING = "reaper/follow_playhead"
REAPER_PLAYHEAD_COLOR_SETTING = "reaper/playhead_color"


class _ReaperSettingsNotifier(QObject):
    changed = Signal()  # following turned on or off, or the highlight's color changed


_notifier: _ReaperSettingsNotifier | None = None


def get_reaper_settings_notifier() -> _ReaperSettingsNotifier:
    """The object telling every Script tab that following or its color changed."""
    global _notifier
    if _notifier is None:
        _notifier = _ReaperSettingsNotifier()
    return _notifier


def read_is_playhead_followed() -> bool:
    """Whether Script ▸ Script follows Reaper's playhead (off until the user turns it on in Settings ▸ Reaper)."""
    return QSettings().value(REAPER_FOLLOW_PLAYHEAD_SETTING, False, bool)


def save_is_playhead_followed(is_followed: bool) -> None:
    """Save whether the script follows Reaper's playhead, and tell the app."""
    QSettings().setValue(REAPER_FOLLOW_PLAYHEAD_SETTING, is_followed)
    get_reaper_settings_notifier().changed.emit()


def read_playhead_color() -> str:
    """The color of the script's lines under Reaper's playhead ("#rrggbb"): the user's, else the theme's warning
    color (an amber, readable in light and dark themes)."""
    return QSettings().value(REAPER_PLAYHEAD_COLOR_SETTING, "", str) or current_tokens().warning


def save_playhead_color(color: str) -> None:
    """Save the color of Reaper's playhead in the script, and tell the app."""
    QSettings().setValue(REAPER_PLAYHEAD_COLOR_SETTING, color)
    get_reaper_settings_notifier().changed.emit()
