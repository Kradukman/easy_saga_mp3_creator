"""The takes of the rushes in Rushes ▸ Takes: Dialog, Character, Kind, Score, Rush, Start, one row per take.

A clip linked to no dialog shows what it says, in italics, with no character nor score. In dialog order at first (a
click on a header sorts by that column). The Kind cell is a list of the kinds in each row
("No kind" clears it): the table only asks (`kind_chosen`), the tab applies it. A kind found by the linking is in
italics, the user's in plain text, as in the Rushes tab. The rows are filtered on rush
(`set_shown_rush`), character (`set_shown_speaker`) and kind (`set_shown_kinds`, several kinds at once). Cmd/Ctrl+C
copies the current cell.
"""

from PySide6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QKeySequence, QResizeEvent, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QHeaderView,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from easy_saga.audio.time_code import format_time_code
from easy_saga.core.episode.rushes.character_takes import CharacterTake
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.layout_helpers import configure_list_view
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.episode.rushes.take_kind_presentation import (
    ALL_KINDS_IN_MENU_ORDER,
    get_take_kind_icon,
    get_take_kind_name,
)

DIALOG_COLUMN, CHARACTER_COLUMN, KIND_COLUMN, SCORE_COLUMN, RUSH_COLUMN, START_COLUMN = range(6)
NOT_LINKED = "\x00not linked"  # `set_shown_speaker`: the clips linked to no dialog (never a character's name)
_TAKE_ROLE = Qt.ItemDataRole.UserRole + 1  # the CharacterTake of the row (on the Dialog cell)
_SORT_ROLE = Qt.ItemDataRole.UserRole + 2  # what a column sorts by (dialog order, score…)
_KIND_ROLE = Qt.ItemDataRole.UserRole + 3  # the kind's key of the row (`_kind_key`, on the Kind cell)


def get_kind_text(take_kind: TakeKind | None) -> str:
    return get_take_kind_name(take_kind) if take_kind is not None else QApplication.translate("TakesTable", "No kind")


class TakesTable(QWidget):
    take_chosen = Signal(object)  # CharacterTake, or None: another clip chosen
    kind_chosen = Signal(object, object)  # CharacterTake, TakeKind or None

    def __init__(self) -> None:
        super().__init__()
        self._takes: list[CharacterTake] = []
        self.chosen_take: CharacterTake | None = None
        self.takes_model = QStandardItemModel(0, 6, self)
        self.proxy_model = _TakesFilterModel(self)
        self.proxy_model.setSourceModel(self.takes_model)
        self.proxy_model.setSortRole(_SORT_ROLE)
        self.takes_view = QTableView()
        self.takes_view.setModel(self.proxy_model)
        configure_list_view(self.takes_view)
        self.takes_view.verticalHeader().hide()
        header = self.takes_view.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(DIALOG_COLUMN, QHeaderView.ResizeMode.Stretch)  # long dialogs are elided
        self.takes_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)  # the Kind cells are lists
        self.takes_view.setItemDelegateForColumn(KIND_COLUMN, _KindDelegate(self))
        self._open_kind_indexes: list[QPersistentModelIndex] = []  # the Kind cells showing their list
        self._kind_lists_timer = QTimer(self)
        self._kind_lists_timer.setSingleShot(True)
        self._kind_lists_timer.setInterval(0)
        self._kind_lists_timer.timeout.connect(self._show_kind_lists_in_view)
        for rows_signal in (
            self.proxy_model.rowsInserted,
            self.proxy_model.rowsRemoved,
            self.proxy_model.layoutChanged,
            self.proxy_model.modelReset,
        ):
            rows_signal.connect(self._open_kind_lists)
        self.takes_view.verticalScrollBar().valueChanged.connect(self._open_kind_lists)
        self.takes_view.sortByColumn(DIALOG_COLUMN, Qt.SortOrder.AscendingOrder)
        self.takes_view.selectionModel().currentRowChanged.connect(self._on_current_row_changed)
        copy_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Copy), self.takes_view)
        copy_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        copy_shortcut.activated.connect(self._copy_current_cell)
        table_layout = QVBoxLayout(self)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.addWidget(self.takes_view)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self._fit_kind_column)

    def show_takes(self, takes: list[CharacterTake]) -> None:
        """These takes (in dialog order); the chosen take stays chosen when it is still there (same clip)."""
        self._takes = takes
        chosen_clip = _get_clip(self.chosen_take) if self.chosen_take is not None else None
        self.takes_model.removeRows(0, self.takes_model.rowCount())
        for order, take in enumerate(takes):
            self.takes_model.appendRow(self._build_row(order, take))
        self.choose_clip(chosen_clip)

    def set_shown_kinds(self, shown_kinds: set[TakeKind | None]) -> None:
        """Only the takes of these kinds (None: the takes with no kind)."""
        self.proxy_model.set_shown_kinds(shown_kinds)

    def set_shown_rush(self, rush_path: str | None) -> None:
        """Only the takes of this rush (None: of every rush)."""
        self.proxy_model.set_shown_rush(rush_path)

    def set_shown_speaker(self, speaker: str | None) -> None:
        """Only the takes of this character (None: of every character; `NOT_LINKED`: the clips of none)."""
        self.proxy_model.set_shown_speaker(speaker)

    def count_shown(self) -> int:
        return self.proxy_model.rowCount()

    def choose_clip(self, clip: tuple[str, int] | None) -> None:
        """Select the row of this clip (rush path, row); nothing chosen when it is not shown."""
        for row in range(self.proxy_model.rowCount()):
            row_index = self.proxy_model.index(row, DIALOG_COLUMN)
            if clip is not None and _get_clip(row_index.data(_TAKE_ROLE)) == clip:
                self.takes_view.setCurrentIndex(row_index)
                self._set_chosen_take(row_index.data(_TAKE_ROLE))
                return
        self.takes_view.clearSelection()
        self._set_chosen_take(None)

    def list_shown_rows(self) -> list[list[str]]:
        """The texts of the rows shown (filtered, sorted): what the user sees, for tests."""
        return [
            [self.proxy_model.index(row, column).data() for column in range(self.proxy_model.columnCount())]
            for row in range(self.proxy_model.rowCount())
        ]

    def retranslate(self) -> None:
        self.takes_model.setHorizontalHeaderLabels(
            [
                self.tr("Dialog"),
                self.tr("Character"),
                self.tr("Kind"),
                self.tr("Score"),
                self.tr("Rush"),
                self.tr("Start"),
            ]
        )
        self.takes_model.horizontalHeaderItem(SCORE_COLUMN).setToolTip(
            self.tr("How alike the take and its dialog are (the linking's score)")
        )
        self._fit_kind_column()
        if self._takes:
            self.show_takes(self._takes)  # the kinds' names in the new language

    def _build_row(self, order: int, take: CharacterTake) -> list[QStandardItem]:
        dialog_line = take.dialog_line
        if dialog_line is not None:
            dialog_item = _build_item(dialog_line.text, order)
            dialog_item.setToolTip(f"{dialog_line.scene_title}\n{dialog_line.text}\n\n{take.text}".strip())
        else:  # linked to no dialog: what the clip says, in italics
            dialog_item = _build_item(take.text, order)
            dialog_item.setToolTip(self.tr("Linked to no dialog. The clip says:\n{0}").format(take.text))
            italic_font = dialog_item.font()
            italic_font.setItalic(True)
            dialog_item.setFont(italic_font)
        dialog_item.setData(take, _TAKE_ROLE)
        character_item = _build_item(take.speaker or "", f"{take.speaker or '~'}\t{order:06d}")
        kind_item = _build_item(get_kind_text(take.kind), get_kind_text(take.kind))
        kind_item.setData(_kind_key(take.kind), _KIND_ROLE)
        kind_item.setEditable(True)
        kind_item.setToolTip(self.tr("The kind of this take"))
        kind_font = kind_item.font()
        kind_font.setItalic(not take.is_kind_set_by_user)
        kind_item.setFont(kind_font)
        has_score = take.similarity is not None
        score_item = _build_item(f"{round(take.similarity * 100)} %" if has_score else "", take.similarity or -1.0)
        score_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        rush_name = take.rush_path.replace("\\", "/").rsplit("/", 1)[-1]
        rush_item = _build_item(rush_name, f"{rush_name}\t{take.start_seconds:012.3f}")
        rush_item.setToolTip(take.rush_path)
        start_item = _build_item(format_time_code(take.start_seconds), take.start_seconds)
        return [dialog_item, character_item, kind_item, score_item, rush_item, start_item]

    def _fit_kind_column(self) -> None:
        """The Kind column as wide as a list showing its longest kind (with its arrow)."""
        widest_list = QComboBox()
        for take_kind in (None, *ALL_KINDS_IN_MENU_ORDER):
            widest_list.addItem(get_take_kind_icon(take_kind), get_kind_text(take_kind))
        header = self.takes_view.horizontalHeader()
        header.setSectionResizeMode(KIND_COLUMN, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(KIND_COLUMN, widest_list.sizeHint().width())
        widest_list.deleteLater()

    def _open_kind_lists(self) -> None:
        """The rows in view have their kind list in the Kind cell; the others' lists are closed (a list per row of a
        big episode would take seconds: 1 212 clips in Tasheman 8). Called on the next pass after a change."""
        self._kind_lists_timer.start()

    def _show_kind_lists_in_view(self) -> None:
        first_row = max(0, self.takes_view.rowAt(0))
        last_row = self.takes_view.rowAt(self.takes_view.viewport().height())
        last_row = self.proxy_model.rowCount() - 1 if last_row < 0 else last_row
        rows_in_view = range(first_row, last_row + 1) if self.proxy_model.rowCount() else range(0)
        wanted = [QPersistentModelIndex(self.proxy_model.index(row, KIND_COLUMN)) for row in rows_in_view]
        for open_index in self._open_kind_indexes:
            if open_index.isValid() and open_index not in wanted:
                self.takes_view.closePersistentEditor(open_index)
        for kind_index in wanted:
            if not self.takes_view.isPersistentEditorOpen(kind_index):
                self.takes_view.openPersistentEditor(kind_index)
        self._open_kind_indexes = wanted

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._open_kind_lists()  # more or fewer rows in view

    def _on_current_row_changed(self, current_index: QModelIndex, _previous_index: QModelIndex) -> None:
        take = current_index.siblingAtColumn(DIALOG_COLUMN).data(_TAKE_ROLE) if current_index.isValid() else None
        self._set_chosen_take(take)

    def _set_chosen_take(self, take: CharacterTake | None) -> None:
        """`take_chosen` when another clip is chosen (the same clip with a new kind is not a new choice)."""
        is_other_clip = (_get_clip(take) if take else None) != (
            _get_clip(self.chosen_take) if self.chosen_take else None
        )
        self.chosen_take = take
        if is_other_clip:
            self.take_chosen.emit(take)

    def _copy_current_cell(self) -> None:
        if self.takes_view.currentIndex().isValid():
            QApplication.clipboard().setText(str(self.takes_view.currentIndex().data()))


class _TakesFilterModel(QSortFilterProxyModel):
    """Keeps the rows of the shown rush and character (None: all) whose kind is shown (all at first)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._shown_kind_keys = {_kind_key(take_kind) for take_kind in (None, *ALL_KINDS_IN_MENU_ORDER)}
        self._shown_rush_path: str | None = None
        self._shown_speaker: str | None = None

    def set_shown_kinds(self, shown_kinds: set[TakeKind | None]) -> None:
        self.beginFilterChange()
        self._shown_kind_keys = {_kind_key(take_kind) for take_kind in shown_kinds}
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def set_shown_rush(self, rush_path: str | None) -> None:
        self.beginFilterChange()
        self._shown_rush_path = rush_path
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def set_shown_speaker(self, speaker: str | None) -> None:
        self.beginFilterChange()
        self._shown_speaker = speaker
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex | QPersistentModelIndex) -> bool:
        source_model = self.sourceModel()
        if source_model.index(source_row, KIND_COLUMN, source_parent).data(_KIND_ROLE) not in self._shown_kind_keys:
            return False
        take = source_model.index(source_row, DIALOG_COLUMN, source_parent).data(_TAKE_ROLE)
        if self._shown_rush_path is not None and take.rush_path != self._shown_rush_path:
            return False
        if self._shown_speaker == NOT_LINKED:
            return take.speaker is None
        return self._shown_speaker is None or take.speaker == self._shown_speaker


class _KindDelegate(QStyledItemDelegate):
    """The Kind cell is a list of the kinds (always shown); a kind picked goes to the table's `kind_chosen`."""

    def __init__(self, takes_table: TakesTable) -> None:
        super().__init__(takes_table)
        self._takes_table = takes_table

    def createEditor(
        self, parent: QWidget, _option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QWidget:
        kind_combo = QComboBox(parent)
        for take_kind in (None, *ALL_KINDS_IN_MENU_ORDER):
            kind_combo.addItem(get_take_kind_icon(take_kind), get_kind_text(take_kind), _kind_key(take_kind))
        kind_index = QPersistentModelIndex(index)
        kind_combo.activated.connect(lambda _row: self._on_kind_picked(kind_combo, kind_index))
        return kind_combo

    def setEditorData(self, editor: QWidget, index: QModelIndex | QPersistentModelIndex) -> None:
        editor.setCurrentIndex(max(0, editor.findData(index.data(_KIND_ROLE))))
        editor.setFont(index.data(Qt.ItemDataRole.FontRole))  # automatic kinds in italics
        editor.setToolTip(index.data(Qt.ItemDataRole.ToolTipRole))

    def updateEditorGeometry(
        self, editor: QWidget, option: QStyleOptionViewItem, _index: QModelIndex | QPersistentModelIndex
    ) -> None:
        editor.setGeometry(option.rect)  # the whole cell

    def setModelData(
        self, _editor: QWidget, _model: QAbstractItemModel, _index: QModelIndex | QPersistentModelIndex
    ) -> None:
        """Nothing written in the model: the tab applies the kind to the transcript, then shows the takes again."""

    def _on_kind_picked(self, kind_combo: QComboBox, kind_index: QPersistentModelIndex) -> None:
        if not kind_index.isValid():
            return
        chosen_kind = TakeKind(kind_combo.currentData()) if kind_combo.currentData() else None
        take = kind_index.sibling(kind_index.row(), DIALOG_COLUMN).data(_TAKE_ROLE)
        if chosen_kind != take.kind or not take.is_kind_set_by_user:
            # After the list's own signal returns: the table is rebuilt (and this list deleted) by the tab.
            QTimer.singleShot(0, lambda: self._takes_table.kind_chosen.emit(take, chosen_kind))


def _build_item(text: str, sort_value: object) -> QStandardItem:
    item = QStandardItem(text)
    item.setData(sort_value, _SORT_ROLE)
    item.setEditable(False)
    return item


def _kind_key(take_kind: TakeKind | None) -> str:
    """A kind as a plain string for Qt's roles ("" for no kind)."""
    return take_kind.value if take_kind is not None else ""


def _get_clip(take: CharacterTake) -> tuple[str, int]:
    return take.rush_path, take.row
