"""The left column of Rushes ▸ Characters, like Script ▸ Characters: "Search a character" above the characters
(dialogs, takes), "Search scene or text" above the chosen one's dialogs (with their takes), in a splitter.

Both are `DataTable`s (`ui/common/tables/`: resizable columns, sortable, Cmd/Ctrl+C copies the current cell). A click
on a dialog chooses it (the episode's selection, which both lists follow).
Each character has a colored mark: red when none of its dialogs has a take yet, orange when some have none, green when
every one has (improvisations never count). "Next missing dialog" chooses the chosen character's next dialog without
a take, in the list's order (back to the first after the last).
"""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSplitter, QVBoxLayout, QWidget

from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.core.episode.rushes.dialog_takes import ClipPlace
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.color_icons import build_color_icon
from easy_saga.ui.common.episode_selection import EpisodeSelection, SelectionFocus
from easy_saga.ui.common.layout_helpers import stack_vertically
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn
from easy_saga.ui.common.theme.active_theme import current_theme, current_tokens
from easy_saga.ui.common.theme.spacing import SPACING_S

CHARACTER_NAME_COLUMN, CHARACTER_DIALOGS_COLUMN, CHARACTER_TAKES_COLUMN = range(3)
LINE_SCENE_COLUMN, LINE_TEXT_COLUMN, LINE_TAKES_COLUMN = range(3)
_RIGHT_ALIGNED = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


@dataclass(frozen=True)
class CharacterRow:
    """A character of the list: its dialogs, its takes, its dialogs recorded."""

    speaker: str
    dialog_count: int
    take_count: int
    recorded_count: int  # its dialogs with a take


_DEFAULT_LIST_SIZES = [300, 300]
_COMPLETENESS_SYMBOLS = {"danger": "✗", "warning": "!", "success": "✓"}  # nothing, some, all recorded


@dataclass(frozen=True)
class DialogRow:
    """A dialog of the chosen character, with its number of takes."""

    dialog_line: DialogLine
    take_count: int


class CharacterDialogLists(QWidget):
    """The characters and the chosen one's dialogs, each with its number of takes."""

    def __init__(self, selection: EpisodeSelection) -> None:
        super().__init__()
        self._dialog_lines: tuple[DialogLine, ...] = ()
        self._takes_by_dialog: dict[int, list[ClipPlace]] = {}
        self._selection = selection
        self._is_following = False  # rows chosen to show the selection: not a choice of the user
        self.character_search_field = SearchField()
        self.characters_table = DataTable(self._build_character_columns(), lambda row: row.speaker)
        self.characters_view = self.characters_table.view
        self.character_search_field.textChanged.connect(self._on_character_search_changed)
        self.characters_table.row_chosen.connect(self._on_character_chosen)
        self.dialog_search_field = SearchField()
        self.dialogs_table = DataTable(self._build_dialog_columns(), lambda row: row.dialog_line.line_index)
        self.dialogs_view = self.dialogs_table.view
        self.dialog_search_field.textChanged.connect(self._on_dialog_search_changed)
        selection.character_changed.connect(lambda _character_name: self._show_chosen_character())
        selection.dialogs_changed.connect(lambda _dialogs: self._show_chosen_dialog())
        self.characters_view.clicked.connect(
            lambda index: self._on_character_chosen(self.characters_table.get_row_at(index))
        )
        self.dialogs_view.clicked.connect(lambda index: self._choose_dialog_row(self.dialogs_table.get_row_at(index)))
        self.next_missing_button = QPushButton()
        self.next_missing_button.clicked.connect(self._on_next_missing_clicked)
        lists_splitter = QSplitter(Qt.Orientation.Vertical)
        characters_list = stack_vertically(self.character_search_field, self.characters_table)
        self.characters_area = DockableArea("rushes.characters.list", content=characters_list)
        dialogs_list = stack_vertically(self._build_dialogs_header(), self.dialogs_table)
        self.dialogs_area = DockableArea("rushes.characters.dialogs", content=dialogs_list)
        lists_splitter.addWidget(self.characters_area.home)
        lists_splitter.addWidget(self.dialogs_area.home)
        remember_splitter_sizes(lists_splitter, "rushes/dialog_lists_splitter_state", _DEFAULT_LIST_SIZES)
        lists_layout = QVBoxLayout(self)
        lists_layout.setContentsMargins(0, 0, 0, 0)
        lists_layout.addWidget(lists_splitter)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self._fill_characters)

    def set_dialogs(self, dialog_lines: tuple[DialogLine, ...], takes_by_dialog: dict[int, list[ClipPlace]]) -> None:
        """The script's dialogs and their takes; the same character and dialog stay chosen if still there."""
        self._dialog_lines = dialog_lines
        self._takes_by_dialog = takes_by_dialog
        self._fill_characters()
        self._show_chosen_character()

    def select_character(self, speaker: str) -> None:
        """Choose that character in the episode."""
        self._selection.choose_character(speaker)

    def choose_dialog_at(self, row: int) -> None:
        """Choose the dialog on this (sorted, filtered) row of the dialogs list."""
        proxy_model = self.dialogs_table.proxy_model
        if 0 <= row < proxy_model.rowCount():
            dialog_row = self.dialogs_table.get_row_at(proxy_model.index(row, LINE_TEXT_COLUMN))
            self._choose_dialog_row(dialog_row)

    def retranslate(self) -> None:
        self.character_search_field.setPlaceholderText(self.tr("Search a character"))
        self.dialog_search_field.setPlaceholderText(self.tr("Search scene or text"))
        self.characters_table.setAccessibleName(self.tr("Recorded characters"))
        self.dialogs_table.setAccessibleName(self.tr("Dialogs"))
        self.next_missing_button.setToolTip(self.tr("Choose the next dialog of this character with no take yet"))
        self._show_missing_count()

    def _build_character_columns(self) -> list[TableColumn]:
        return [
            TableColumn(
                lambda: self.tr("Character"),
                lambda row: row.speaker,
                tooltip=lambda row: self.tr("{0} of {1} dialogs recorded").format(row.recorded_count, row.dialog_count),
                icon=_build_completeness_mark,
            ),
            _build_count_column(lambda: self.tr("Dialogs"), lambda row: row.dialog_count),
            _build_count_column(lambda: self.tr("Takes"), lambda row: row.take_count),
        ]

    def _build_dialog_columns(self) -> list[TableColumn]:
        return [
            TableColumn(lambda: self.tr("Scene"), lambda row: row.dialog_line.scene_title),
            TableColumn(lambda: self.tr("Dialog"), lambda row: row.dialog_line.text, width_cap=420),
            _build_count_column(lambda: self.tr("Takes"), lambda row: row.take_count),
        ]

    def _build_dialogs_header(self) -> QWidget:
        """The dialogs' search field, then the Next missing dialog button."""
        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(SPACING_S)
        header_layout.addWidget(self.dialog_search_field, 1)
        header_layout.addWidget(self.next_missing_button)
        return header

    def _fill_characters(self) -> None:
        """The characters in the order they first speak, with their counts and completeness mark."""
        counts: dict[str, list[int]] = {}  # speaker: dialogs, takes, recorded dialogs
        for dialog_line in self._dialog_lines:
            take_count = self._count_takes(dialog_line)
            for speaker in dialog_line.speakers:
                speaker_counts = counts.setdefault(speaker, [0, 0, 0])
                speaker_counts[0] += 1
                speaker_counts[1] += take_count
                speaker_counts[2] += 1 if take_count else 0
        self._is_following = True
        self.characters_table.set_rows([CharacterRow(speaker, *counts[speaker]) for speaker in counts])
        self._is_following = False

    def _fill_dialogs(self, speaker: str) -> None:
        dialog_rows = [
            DialogRow(dialog_line, self._count_takes(dialog_line))
            for dialog_line in self._dialog_lines
            if speaker in dialog_line.speakers
        ]
        self.dialogs_table.set_rows(dialog_rows)
        self._show_chosen_dialog()
        self._show_missing_count()

    def _show_missing_count(self) -> None:
        missing_count = sum(1 for row in self.dialogs_table.rows if row.take_count == 0)
        self.next_missing_button.setText(self.tr("Next missing dialog ({0})").format(missing_count))
        self.next_missing_button.setEnabled(missing_count > 0)

    def _on_next_missing_clicked(self) -> None:
        """The next dialog without a take after the chosen one, in the list as sorted and filtered."""
        proxy_model = self.dialogs_table.proxy_model
        row_count = proxy_model.rowCount()
        current_row = self.dialogs_view.currentIndex().row()  # -1: none chosen, start at the top
        for step in range(1, row_count + 1):
            row = (current_row + step) % row_count
            if self.dialogs_table.get_row_at(proxy_model.index(row, 0)).take_count == 0:
                self.choose_dialog_at(row)
                return

    def _count_takes(self, dialog_line: DialogLine) -> int:
        return len(self._takes_by_dialog.get(dialog_line.line_index, ()))

    def _on_character_chosen(self, character_row: CharacterRow | None) -> None:
        # None: hidden by the search, or gone from the script.
        if character_row is not None and not self._is_following:
            self._selection.choose_character(character_row.speaker)

    def _show_chosen_character(self) -> None:
        """The episode's chosen character, with their dialogs (also when the search hides them)."""
        character_name = self._selection.character_name
        self._select_chosen_character()
        self._fill_dialogs(character_name)

    def _select_chosen_character(self) -> None:
        self._is_following = True
        self.characters_table.choose_row_by_key(self._selection.character_name or None)
        self._is_following = False

    def _show_chosen_dialog(self) -> None:
        character_name = self._selection.character_name
        dialog_line = next((line for line in self._selection.dialogs if character_name in line.speakers), None)
        self.dialogs_table.choose_row_by_key(dialog_line.line_index if dialog_line is not None else None)

    def _on_character_search_changed(self, search_text: str) -> None:
        self._is_following = True
        self.characters_table.set_search_text(search_text)
        self._select_chosen_character()

    def _on_dialog_search_changed(self, search_text: str) -> None:
        self.dialogs_table.set_search_text(search_text)
        self._show_chosen_dialog()

    def _choose_dialog_row(self, dialog_row: DialogRow | None) -> None:
        if dialog_row is not None:
            self._selection.choose_dialogs((dialog_row.dialog_line,), SelectionFocus.CHARACTER)


def get_completeness_token(recorded_count: int, dialog_count: int) -> str:
    """The theme color of a character's mark: "danger" (nothing recorded), "warning" (some) or "success" (all)."""
    if recorded_count == 0:
        return "danger"
    if recorded_count < dialog_count:
        return "warning"
    return "success"


def _build_completeness_mark(character_row: CharacterRow) -> QIcon:
    """Red, orange or green before the character's name, in the theme's colors (✗, ! or ✓ on it when the theme
    shows symbols on the color marks)."""
    mark_token = get_completeness_token(character_row.recorded_count, character_row.dialog_count)
    symbol = _COMPLETENESS_SYMBOLS[mark_token] if current_theme().marks_with_symbols else ""
    return build_color_icon(getattr(current_tokens(), mark_token), symbol=symbol)


def _build_count_column(title: Callable[[], str], read_count: Callable[[object], int]) -> TableColumn:
    return TableColumn(title, lambda row: str(read_count(row)), sort_value=read_count, alignment=_RIGHT_ALIGNED)
