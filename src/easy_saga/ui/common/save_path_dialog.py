"""Where to save a file of one type, asked one way (a Reaper project, a Fountain script, a project folder).

The extension is added when the user did not type it, without cutting a dotted name ("Ep 1.5" → "Ep 1.5.rpp"): Linux's
file dialogs do not add it themselves.
"""

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QWidget

from easy_saga.core.common.file_writing import with_extension


def ask_save_path(parent: QWidget, title: str, proposed_path: Path, file_filter: str, extension: str) -> Path | None:
    """The path the user chose, ending with `extension` (".rpp"), or None when cancelled."""
    chosen_path, _selected_filter = QFileDialog.getSaveFileName(parent, title, str(proposed_path), file_filter)
    return with_extension(Path(chosen_path), extension) if chosen_path else None
