"""A read-only table of script dialogs, one per row (character, scene, text): the dialog picker, the missing
dialogs of a character."""

from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from easy_saga.core.episode.rushes.dialog_matching import DialogLine

SPEAKER_COLUMN, SCENE_COLUMN, TEXT_COLUMN = range(3)


def fill_dialogs_table(dialogs_table: QTableWidget, dialog_lines: tuple[DialogLine, ...]) -> None:
    """One row per dialog, whole rows selected, nothing editable, the text column taking the room left."""
    dialogs_table.setColumnCount(3)
    dialogs_table.setRowCount(len(dialog_lines))
    dialogs_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    dialogs_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    dialogs_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    dialogs_table.verticalHeader().setVisible(False)
    header = dialogs_table.horizontalHeader()
    header.setSectionResizeMode(SPEAKER_COLUMN, QHeaderView.ResizeMode.ResizeToContents)  # its title too
    header.setSectionResizeMode(SCENE_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(TEXT_COLUMN, QHeaderView.ResizeMode.Stretch)
    for row, dialog_line in enumerate(dialog_lines):
        row_texts = {
            SPEAKER_COLUMN: dialog_line.speaker,
            SCENE_COLUMN: dialog_line.scene_title,
            TEXT_COLUMN: dialog_line.text,
        }
        for column, text in row_texts.items():
            dialogs_table.setItem(row, column, QTableWidgetItem(text))
