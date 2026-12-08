"""A read-only table of script dialogs, one per row (character, scene, text): the dialog picker, the missing
dialogs of a character. A `DataTable` (`ui/common/tables/`): resizable columns, sortable, Cmd/Ctrl+C."""

from PySide6.QtCore import QCoreApplication

from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn

SPEAKER_COLUMN, SCENE_COLUMN, TEXT_COLUMN = range(3)


def build_dialogs_table(dialog_lines: tuple[DialogLine, ...], is_speaker_shown: bool = True) -> DataTable:
    """One row per dialog (keyed by its line); without the Character column when they are all one character's."""
    columns = [
        TableColumn(
            lambda: QCoreApplication.translate("DialogsTable", "Character"),
            lambda dialog_line: dialog_line.speaker,
            is_hidden=lambda: not is_speaker_shown,
        ),
        TableColumn(
            lambda: QCoreApplication.translate("DialogsTable", "Scene"), lambda dialog_line: dialog_line.scene_title
        ),
        TableColumn(
            lambda: QCoreApplication.translate("DialogsTable", "Dialog"),
            lambda dialog_line: dialog_line.text,
            width_cap=480,
        ),
    ]
    dialogs_table = DataTable(columns, lambda dialog_line: dialog_line.line_index)
    dialogs_table.set_rows(list(dialog_lines))
    return dialogs_table
