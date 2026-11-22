"""The left column of Rushes ▸ Characters, like Script ▸ Characters: "Search a character" above the characters
(dialogs, takes), "Search scene or text" above the chosen one's dialogs (with their takes), in a splitter.

Both are tree views on sortable models (whole-row selection, alternating rows, compact columns). A click on a dialog
chooses it (`dialog_chosen`); Cmd/Ctrl+C copies the current cell.
Each character has a colored mark: red when none of its dialogs has a take yet, orange when some have none, green when
every one has (improvisations never count). "Next missing dialog" chooses the chosen character's next dialog without
a take, in the list's order (back to the first after the last).
"""

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QSplitter, QTreeView, QVBoxLayout, QWidget

from easy_saga.core.episode.rushes.dialog_matching import ClipPlace
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon
from easy_saga.ui.common.layout_helpers import configure_list_view, stack_vertically
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.ui.common.theme.spacing import SPACING_S

CHARACTER_NAME_COLUMN, CHARACTER_DIALOGS_COLUMN, CHARACTER_TAKES_COLUMN = range(3)
LINE_SCENE_COLUMN, LINE_TEXT_COLUMN, LINE_TAKES_COLUMN = range(3)
_DIALOG_ROLE = Qt.ItemDataRole.UserRole + 1  # the DialogLine of a dialog row
_RECORDED_COUNT_ROLE = Qt.ItemDataRole.UserRole + 2  # on a character's name: its dialogs with a take


class CharacterDialogLists(QWidget):
    """The characters and the chosen one's dialogs, each with its number of takes."""

    dialog_chosen = Signal(object)  # DialogLine, or None (the chosen dialog is gone)

    def __init__(self) -> None:
        super().__init__()
        self._dialog_lines: tuple[DialogLine, ...] = ()
        self._takes_by_dialog: dict[int, list[ClipPlace]] = {}
        self.chosen_dialog: DialogLine | None = None
        self.character_search_field = SearchField()
        self.characters_model = QStandardItemModel(0, 3, self)
        self.characters_view = _build_list_view(self.characters_model, filter_column=CHARACTER_NAME_COLUMN)
        self.character_search_field.textChanged.connect(self.characters_view.model().setFilterFixedString)
        self.characters_view.selectionModel().currentRowChanged.connect(self._on_character_chosen)
        self.dialog_search_field = SearchField()
        self.dialogs_model = QStandardItemModel(0, 3, self)
        self.dialogs_view = _build_list_view(self.dialogs_model, filter_column=-1)  # scene or text
        self.dialog_search_field.textChanged.connect(self.dialogs_view.model().setFilterFixedString)
        self.dialogs_view.clicked.connect(self._on_dialog_clicked)
        self.next_missing_button = QPushButton()
        self.next_missing_button.clicked.connect(self._on_next_missing_clicked)
        lists_splitter = QSplitter(Qt.Orientation.Vertical)
        lists_splitter.addWidget(stack_vertically(self.character_search_field, self.characters_view))
        lists_splitter.addWidget(stack_vertically(self._build_dialogs_header(), self.dialogs_view))
        lists_layout = QVBoxLayout(self)
        lists_layout.setContentsMargins(0, 0, 0, 0)
        lists_layout.addWidget(lists_splitter)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self._show_completeness_marks)

    def set_dialogs(self, dialog_lines: tuple[DialogLine, ...], takes_by_dialog: dict[int, list[ClipPlace]]) -> None:
        """The script's dialogs and their takes; the same character and dialog stay chosen if still there."""
        chosen_speaker = self.get_chosen_speaker()
        self._dialog_lines = dialog_lines
        self._takes_by_dialog = takes_by_dialog
        self._fill_characters()
        self.select_character(chosen_speaker)
        if self.chosen_dialog not in dialog_lines:
            self.chosen_dialog = None
            self.dialog_chosen.emit(None)

    def get_chosen_speaker(self) -> str:
        current_index = self.characters_view.currentIndex()
        return current_index.siblingAtColumn(CHARACTER_NAME_COLUMN).data() if current_index.isValid() else ""

    def select_character(self, speaker: str) -> None:
        proxy_model = self.characters_view.model()
        for row in range(proxy_model.rowCount()):
            name_index = proxy_model.index(row, CHARACTER_NAME_COLUMN)
            if name_index.data() == speaker:
                self.characters_view.setCurrentIndex(name_index)
                self._fill_dialogs(speaker)  # the current row may not change: fill anyway
                return
        self._fill_dialogs("")

    def choose_dialog_at(self, row: int) -> None:
        """Choose the dialog on this (sorted, filtered) row of the dialogs list."""
        proxy_model = self.dialogs_view.model()
        if 0 <= row < proxy_model.rowCount():
            self.dialogs_view.setCurrentIndex(proxy_model.index(row, LINE_TEXT_COLUMN))
            self._on_dialog_clicked(proxy_model.index(row, LINE_TEXT_COLUMN))

    def retranslate(self) -> None:
        self.character_search_field.setPlaceholderText(self.tr("Search a character"))
        self.dialog_search_field.setPlaceholderText(self.tr("Search scene or text"))
        self.characters_model.setHorizontalHeaderLabels([self.tr("Character"), self.tr("Dialogs"), self.tr("Takes")])
        self.dialogs_model.setHorizontalHeaderLabels([self.tr("Scene"), self.tr("Dialog"), self.tr("Takes")])
        self.next_missing_button.setToolTip(self.tr("Choose the next dialog of this character with no take yet"))
        self._show_completeness_marks()
        self._show_missing_count()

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
        dialog_counts: dict[str, int] = {}
        take_counts: dict[str, int] = {}
        recorded_counts: dict[str, int] = {}
        for dialog_line in self._dialog_lines:
            speaker, take_count = dialog_line.speaker, self._count_takes(dialog_line)
            dialog_counts[speaker] = dialog_counts.get(speaker, 0) + 1
            take_counts[speaker] = take_counts.get(speaker, 0) + take_count
            recorded_counts[speaker] = recorded_counts.get(speaker, 0) + (1 if take_count else 0)
        self.characters_view.selectionModel().blockSignals(True)
        self.characters_model.removeRows(0, self.characters_model.rowCount())
        for speaker, dialog_count in dialog_counts.items():  # in the order they first speak
            character_row = _build_row((speaker, dialog_count, take_counts[speaker]))
            character_row[CHARACTER_NAME_COLUMN].setData(recorded_counts[speaker], _RECORDED_COUNT_ROLE)
            self.characters_model.appendRow(character_row)
        self.characters_view.selectionModel().blockSignals(False)
        self._show_completeness_marks()

    def _show_completeness_marks(self) -> None:
        """Red, orange or green before each character's name, in the theme's colors; the tooltip counts."""
        theme_tokens = current_tokens()
        for row in range(self.characters_model.rowCount()):
            name_item = self.characters_model.item(row, CHARACTER_NAME_COLUMN)
            recorded_count = name_item.data(_RECORDED_COUNT_ROLE)
            dialog_count = self.characters_model.item(row, CHARACTER_DIALOGS_COLUMN).data(Qt.ItemDataRole.DisplayRole)
            mark_color = getattr(theme_tokens, get_completeness_token(recorded_count, dialog_count))
            name_item.setIcon(build_color_swatch_icon(mark_color))
            name_item.setToolTip(self.tr("{0} of {1} dialogs recorded").format(recorded_count, dialog_count))

    def _fill_dialogs(self, speaker: str) -> None:
        self.dialogs_model.removeRows(0, self.dialogs_model.rowCount())
        for dialog_line in self._dialog_lines:
            if dialog_line.speaker != speaker:
                continue
            dialog_row = _build_row((dialog_line.scene_title, dialog_line.text, self._count_takes(dialog_line)))
            dialog_row[0].setData(dialog_line, _DIALOG_ROLE)
            self.dialogs_model.appendRow(dialog_row)
            if dialog_line == self.chosen_dialog:
                proxy_index = self.dialogs_view.model().mapFromSource(dialog_row[0].index())
                self.dialogs_view.setCurrentIndex(proxy_index)
        self._show_missing_count()

    def _show_missing_count(self) -> None:
        missing_count = sum(
            1
            for row in range(self.dialogs_model.rowCount())
            if self.dialogs_model.item(row, LINE_TAKES_COLUMN).data(Qt.ItemDataRole.DisplayRole) == 0
        )
        self.next_missing_button.setText(self.tr("Next missing dialog ({0})").format(missing_count))
        self.next_missing_button.setEnabled(missing_count > 0)

    def _on_next_missing_clicked(self) -> None:
        """The next dialog without a take after the chosen one, in the list as sorted and filtered."""
        proxy_model = self.dialogs_view.model()
        row_count = proxy_model.rowCount()
        current_row = self.dialogs_view.currentIndex().row()  # -1: none chosen, start at the top
        for step in range(1, row_count + 1):
            row = (current_row + step) % row_count
            if proxy_model.index(row, LINE_TAKES_COLUMN).data() == 0:
                self.choose_dialog_at(row)
                return

    def _count_takes(self, dialog_line: DialogLine) -> int:
        return len(self._takes_by_dialog.get(dialog_line.line_index, ()))

    def _on_character_chosen(self, current_index: QModelIndex, _previous_index: QModelIndex) -> None:
        speaker = current_index.siblingAtColumn(CHARACTER_NAME_COLUMN).data() if current_index.isValid() else ""
        if self.chosen_dialog is not None and self.chosen_dialog.speaker != speaker:
            self.chosen_dialog = None
            self.dialog_chosen.emit(None)
        self._fill_dialogs(speaker)

    def _on_dialog_clicked(self, proxy_index: QModelIndex) -> None:
        self.chosen_dialog = proxy_index.siblingAtColumn(LINE_SCENE_COLUMN).data(_DIALOG_ROLE)
        self.dialog_chosen.emit(self.chosen_dialog)


def get_completeness_token(recorded_count: int, dialog_count: int) -> str:
    """The theme color of a character's mark: "danger" (nothing recorded), "warning" (some) or "success" (all)."""
    if recorded_count == 0:
        return "danger"
    if recorded_count < dialog_count:
        return "warning"
    return "success"


def _build_list_view(source_model: QStandardItemModel, filter_column: int) -> QTreeView:
    """A tree view of a flat list, searchable (`filter_column`, -1: every column) and sortable, like Script's."""
    proxy_model = QSortFilterProxyModel(source_model)
    proxy_model.setSourceModel(source_model)
    proxy_model.setFilterKeyColumn(filter_column)
    proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    list_view = QTreeView()
    list_view.setModel(proxy_model)
    list_view.setRootIsDecorated(False)
    list_view.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
    configure_list_view(list_view)
    list_view.sortByColumn(-1, Qt.SortOrder.AscendingOrder)  # the script's order until a header is clicked
    copy_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Copy), list_view)
    copy_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
    copy_shortcut.activated.connect(lambda: _copy_current_cell(list_view))
    return list_view


def _copy_current_cell(list_view: QTreeView) -> None:
    if list_view.currentIndex().isValid():
        QApplication.clipboard().setText(str(list_view.currentIndex().data()))


def _build_row(cell_values: tuple[str | int, ...]) -> list[QStandardItem]:
    """Read-only cells; numbers stay numbers, so their column sorts by value."""
    row_items = []
    for cell_value in cell_values:
        cell_item = QStandardItem()
        cell_item.setData(cell_value, Qt.ItemDataRole.DisplayRole)
        cell_item.setEditable(False)
        row_items.append(cell_item)
    return row_items
