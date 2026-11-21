"""Choose the script dialog a clip is a take of: a search over the episode's dialogs (character, scene, text).

It opens on the dialog closest to the clip's words, so the usual choice is just OK.
"""

import difflib

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.rushes.dialog_matching import DialogLine, normalize_words
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.theme.spacing import apply_dialog_margins
from easy_saga.ui.common.theme.style_state import set_primary_buttons

SPEAKER_COLUMN, SCENE_COLUMN, TEXT_COLUMN = range(3)


class DialogPickerDialog(QDialog):
    """The dialogs of the script; the search keeps those whose character, scene or text has the typed words."""

    def __init__(self, dialog_lines: tuple[DialogLine, ...], clip_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dialog_lines = dialog_lines
        self.search_field = SearchField()
        self.search_field.textChanged.connect(self._filter_rows)
        self.dialogs_table = QTableWidget(len(dialog_lines), 3)
        self._fill_table()
        self.dialogs_table.itemDoubleClicked.connect(lambda _item: self.accept())
        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        set_primary_buttons(self.button_box)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.search_field)
        dialog_layout.addWidget(self.dialogs_table)
        dialog_layout.addWidget(self.button_box)
        self.resize(720, 480)
        self._select_closest_dialog(clip_text)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def get_chosen_dialog(self) -> DialogLine | None:
        """The selected dialog (after OK), or None."""
        row = self.dialogs_table.currentRow()
        if row < 0 or self.dialogs_table.isRowHidden(row):
            return None
        return self._dialog_lines[row]

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Link to a dialog"))
        self.search_field.setPlaceholderText(self.tr("Search a character, a scene or words of the dialog"))
        self.dialogs_table.setHorizontalHeaderLabels([self.tr("Character"), self.tr("Scene"), self.tr("Dialog")])

    def _fill_table(self) -> None:
        self.dialogs_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.dialogs_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.dialogs_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.dialogs_table.verticalHeader().setVisible(False)
        self.dialogs_table.horizontalHeader().setSectionResizeMode(TEXT_COLUMN, QHeaderView.ResizeMode.Stretch)
        for row, dialog_line in enumerate(self._dialog_lines):
            row_texts = {
                SPEAKER_COLUMN: dialog_line.speaker,
                SCENE_COLUMN: dialog_line.scene_title,
                TEXT_COLUMN: dialog_line.text,
            }
            for column, text in row_texts.items():
                self.dialogs_table.setItem(row, column, QTableWidgetItem(text))
        self.dialogs_table.resizeColumnToContents(SPEAKER_COLUMN)

    def _filter_rows(self, search_text: str) -> None:
        """Keep the dialogs having every searched word; select the first one kept."""
        searched_words = set(normalize_words(search_text))
        first_kept_row = -1
        for row, dialog_line in enumerate(self._dialog_lines):
            dialog_words = set(normalize_words(f"{dialog_line.speaker} {dialog_line.scene_title} {dialog_line.text}"))
            is_kept = searched_words <= dialog_words
            self.dialogs_table.setRowHidden(row, not is_kept)
            if is_kept and first_kept_row < 0:
                first_kept_row = row
        if first_kept_row < 0:
            self.dialogs_table.clearSelection()
            return
        self.dialogs_table.selectRow(first_kept_row)
        self.dialogs_table.scrollToItem(self.dialogs_table.item(first_kept_row, TEXT_COLUMN))

    def _select_closest_dialog(self, clip_text: str) -> None:
        """Select (and show) the dialog whose words are the most like the clip's."""
        if not self._dialog_lines:
            return
        clip_words = normalize_words(clip_text)
        closest_row = max(
            range(len(self._dialog_lines)),
            key=lambda row: difflib.SequenceMatcher(
                None, clip_words, normalize_words(self._dialog_lines[row].text)
            ).ratio(),
        )
        self.dialogs_table.selectRow(closest_row)
        self.dialogs_table.scrollToItem(self.dialogs_table.item(closest_row, TEXT_COLUMN))
