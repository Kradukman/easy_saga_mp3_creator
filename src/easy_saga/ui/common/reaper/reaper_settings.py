"""The settings about Reaper on this computer (QSettings `reaper/…`): its resource folder (where its plugin lists and
presets are)."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings

from easy_saga.core.reaper.reaper_plugins import find_reaper_resource_folder

REAPER_RESOURCE_FOLDER_SETTING = "reaper/resource_folder"


def read_reaper_resource_folder() -> Path:
    """Reaper's resource folder: the one the user chose, else where Reaper keeps it on this system."""
    chosen_folder = QSettings().value(REAPER_RESOURCE_FOLDER_SETTING, "", str)
    if chosen_folder:
        return Path(chosen_folder)
    return find_reaper_resource_folder(sys.platform, Path.home(), dict(os.environ))
