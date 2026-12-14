"""The file type of Reaper projects in the file dialogs, one way for every dialog (Edit and Mix, Script's playhead).

Both cases of the extension are listed: Reaper often writes "Episode.RPP", and the file dialogs of Linux tell the case
apart (`*.rpp` alone would hide that file there).
"""

from PySide6.QtCore import QCoreApplication

from easy_saga.core.episode.montage.reaper_project import REAPER_PROJECT_EXTENSION


def get_reaper_project_filter() -> str:
    """The translated file type, "Reaper projects (*.rpp *.RPP)"."""
    patterns = f"*.{REAPER_PROJECT_EXTENSION.lower()} *.{REAPER_PROJECT_EXTENSION.upper()}"
    return QCoreApplication.translate("ReaperFileFilter", "Reaper projects ({0})").format(patterns)
