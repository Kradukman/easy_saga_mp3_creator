"""Write the sound library with its tags as Reaper's "Easy Saga sound library" database, and add it to Reaper's
Media Explorer when Reaper is closed (Reaper rewrites its settings when it quits: a change made while it runs would
be lost). Done after each analysis, after a change of the tag settings, and on demand (Tools ▸ Sound analysis…).
"""

from enum import Enum

from easy_saga.core.application.sound_library.library_scan import LibraryFolder
from easy_saga.core.application.sound_library.reaper_database import (
    get_database_path,
    is_database_registered,
    register_database,
)
from easy_saga.core.application.sound_library.reaper_file_list import write_reaper_file_list
from easy_saga.core.application.sound_library.sound_tagging import SoundTagging
from easy_saga.core.reaper.reaper_install import is_reaper_installed, is_reaper_running
from easy_saga.ui.common.reaper.reaper_settings import read_reaper_resource_folder


class ReaperExportState(Enum):
    """What became of the Reaper database: not written, listed in Reaper, or listed once Reaper is closed."""

    NOT_INSTALLED = "not_installed"  # no Reaper settings on this computer: nothing written
    READY = "ready"  # written, and listed in Reaper's Media Explorer
    CLOSE_REAPER = "close_reaper"  # written, but Reaper runs: it will be listed once Reaper is closed


def export_to_reaper(library_folders: list[LibraryFolder], tagging: SoundTagging) -> ReaperExportState:
    """Write the database (every sound, with its tags) and list it in Reaper if possible."""
    resource_folder = read_reaper_resource_folder()  # the one chosen in Settings ▸ Reaper, else Reaper's own
    if not is_reaper_installed(resource_folder):
        return ReaperExportState.NOT_INSTALLED
    tags_by_path = {
        sound.path: tagging.get_tags(sound)
        for library_folder in library_folders
        for sound in library_folder.list_all_audio_files()
    }
    write_reaper_file_list(get_database_path(resource_folder), library_folders, tags_by_path)
    if is_database_registered(resource_folder):
        return ReaperExportState.READY
    if is_reaper_running() is not False:  # running, or cannot be told: reaper.ini is left alone
        return ReaperExportState.CLOSE_REAPER
    register_database(resource_folder)
    return ReaperExportState.READY
