"""The finished episode's subtitles as a table: Checked | Start | End | Kind | Character | Text | Heard | Found.

A `DataTable` like every table of the app (resizable columns, Cmd/Ctrl+C, several rows selected). As in the Rushes'
transcript: a click on a row goes there in the audio; the text and the times are typed in place (F2 or a
double-click); re-assign by a list (a click on the cell, or the right-click menu): Checked, Kind, Character; the
right-click menu also edits, deletes, joins with the next row, splits at the playhead, links to a script line or
unlinks. Space checks or unchecks the selected rows. Every state is said in words: "✓ Checked" / "To check", and
how the row was found ("In order 92 %", "Moved", "Not in the script", "Not heard", "Sound found"…).
"""

import bisect
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QModelIndex, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractItemView, QMenu

from easy_saga.audio.time_code import format_time_code, parse_time_code
from easy_saga.core.episode.finish.final_subtitles import SubtitleRow, SubtitleStatus
from easy_saga.core.episode.finish.finish_script_items import SubtitleKind
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import Choice, ColumnChoices, TableColumn

CHECKED_COLUMN, START_COLUMN, END_COLUMN, KIND_COLUMN, CHARACTER_COLUMN, TEXT_COLUMN, HEARD_COLUMN, FOUND_COLUMN = (
    range(8)
)


@dataclass(frozen=True)
class ShownRow:
    """A subtitle and its place in the subtitles (the table's key)."""

    index: int
    row: SubtitleRow


class SubtitleTable(DataTable):
    """The rows of the subtitles; every change is asked to the owner, who gives the new rows back (`set_rows_of`)."""

    seek_requested = Signal(float)  # seconds: a row clicked
    text_edited = Signal(int, str)  # (row index, text)
    times_edited = Signal(int, float, float)  # (row index, start, end)
    kind_chosen = Signal(list, object)  # (row indexes, SubtitleKind)
    speaker_chosen = Signal(list, str)  # (row indexes, character name; "" for no one)
    checked_chosen = Signal(list, bool)  # (row indexes, is checked)
    delete_requested = Signal(int)
    join_requested = Signal(int)
    split_requested = Signal(int)
    link_requested = Signal(int)
    unlink_requested = Signal(int)

    def __init__(self) -> None:
        self._character_names: tuple[str, ...] = ()
        self._row_starts: list[float] = []
        self._can_split: Callable[[int], bool] = lambda _index: False
        super().__init__(self._build_columns(), lambda shown_row: shown_row.index, is_multi_select=True)
        self.add_row_actions = self._add_row_actions
        self.view.clicked.connect(self._on_cell_clicked)
        self.view.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        for key, slot in ((Qt.Key.Key_F2, self._edit_current_text), (Qt.Key.Key_Space, self._toggle_selected_checks)):
            shortcut = QShortcut(QKeySequence(key), self.view)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(slot)

    def set_rows_of(self, rows: tuple[SubtitleRow, ...]) -> None:
        """Show these rows (the chosen one stays chosen when it is still there)."""
        self._row_starts = [row.start_seconds for row in rows]
        self.set_rows([ShownRow(index, row) for index, row in enumerate(rows)])

    def set_character_names(self, character_names: tuple[str, ...]) -> None:
        """The characters a row can be given (the episode's)."""
        self._character_names = character_names

    def set_split_checker(self, can_split: Callable[[int], bool]) -> None:
        """Tells whether "Split at the playhead" can cut a row."""
        self._can_split = can_split

    def select_index(self, row_index: int) -> None:
        """Choose the row of that subtitle and scroll it to the middle."""
        self.choose_row_by_key(row_index)
        self.view.scrollTo(self.view.currentIndex(), QAbstractItemView.ScrollHint.PositionAtCenter)

    def highlight_time(self, seconds: float) -> None:
        """Choose the row being played (the last one starting at or before `seconds`), unless one is being typed."""
        if self.view.state() == QAbstractItemView.State.EditingState:
            return
        row_index = bisect.bisect_right(self._row_starts, seconds) - 1
        if row_index >= 0 and (self.chosen_row is None or self.chosen_row.index != row_index):
            self.choose_row_by_key(row_index)
            self.view.scrollTo(self.view.currentIndex(), QAbstractItemView.ScrollHint.EnsureVisible)

    def list_selected_indexes(self) -> list[int]:
        """The subtitles of the selected rows."""
        return [shown_row.index for shown_row in self.behavior.list_selected_rows()]

    def build_row_menu(self, row: int | ShownRow) -> QMenu:
        """A row's right-click menu (by its index, or the shown row)."""
        return super().build_row_menu(self.rows[row] if isinstance(row, int) else row)

    def edit_text(self, row_index: int) -> None:
        """Start editing the text of that subtitle."""
        text_index = self.proxy_model.mapFromSource(self.model.index(row_index, TEXT_COLUMN))
        self.view.setCurrentIndex(text_index)
        self.view.edit(text_index)

    # ----- Columns ----------------------------------------------------------------------

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(lambda: self.tr("Checked"), self._describe_check,
                        choices=self._build_choices(lambda: self.tr("Checked"), self._list_check_choices,
                                                    "checked_chosen")),
            TableColumn(lambda: self.tr("Start"), lambda shown: format_time_code(shown.row.start_seconds),
                        sort_value=lambda shown: shown.row.start_seconds,
                        edit_text=lambda shown, text: self._edit_time(shown, text, is_start=True)),
            TableColumn(lambda: self.tr("End"), lambda shown: format_time_code(shown.row.end_seconds),
                        sort_value=lambda shown: shown.row.end_seconds,
                        edit_text=lambda shown, text: self._edit_time(shown, text, is_start=False)),
            TableColumn(lambda: self.tr("Kind"), lambda shown: self.describe_kind(shown.row.kind),
                        choices=self._build_choices(lambda: self.tr("Kind"), self._list_kind_choices,
                                                    "kind_chosen")),
            TableColumn(lambda: self.tr("Character"), lambda shown: shown.row.speaker,
                        choices=self._build_choices(lambda: self.tr("Character"), self._list_speaker_choices,
                                                    "speaker_chosen")),
            TableColumn(lambda: self.tr("Text"), lambda shown: shown.row.text, width_cap=420,
                        edit_text=lambda shown, text: self.text_edited.emit(shown.index, text), is_wrappable=True),
            TableColumn(lambda: self.tr("Heard"), lambda shown: shown.row.heard_text, width_cap=320,
                        is_italic=lambda _shown: True, is_wrappable=True),
            TableColumn(lambda: self.tr("Found"), self._describe_found, tooltip=self._explain_found,
                        sort_value=lambda shown: shown.row.status.value),
        ]  # fmt: skip

    def _build_choices(
        self, title: Callable[[], str], list_choices: Callable[[ShownRow], list[Choice]], signal_name: str
    ) -> ColumnChoices:
        """A re-assign list that changes every selected row when the clicked one is among them (the signal is read
        when a choice is made: the columns are built before the table's signals exist)."""
        return ColumnChoices(
            title,
            list_choices,
            lambda shown, value: getattr(self, signal_name).emit([shown.index], value),
            lambda shown_rows, value: getattr(self, signal_name).emit([shown.index for shown in shown_rows], value),
        )

    def _list_check_choices(self, shown: ShownRow) -> list[Choice]:
        return [
            Choice(self.tr("✓ Checked"), True, is_current=shown.row.is_checked),
            Choice(self.tr("To check"), False, is_current=not shown.row.is_checked),
        ]

    def _list_kind_choices(self, shown: ShownRow) -> list[Choice]:
        return [Choice(self.describe_kind(kind), kind, is_current=shown.row.kind is kind) for kind in SubtitleKind]

    def _list_speaker_choices(self, shown: ShownRow) -> list[Choice]:
        names = ("", *self._character_names)
        return [
            Choice(name or self.tr("No one"), name, is_current=shown.row.speaker == name)
            for name in dict.fromkeys(names)
        ]

    def describe_kind(self, kind: SubtitleKind) -> str:
        """The translated name of a subtitle kind."""
        names = {
            SubtitleKind.DIALOG: self.tr("Dialog"),
            SubtitleKind.CHARACTER_SOUND: self.tr("Character sound"),
            SubtitleKind.SOUND_DESIGN: self.tr("Sound design"),
            SubtitleKind.INDICATION: self.tr("Indication"),
        }
        return names[kind]

    def _describe_check(self, shown: ShownRow) -> str:
        if not shown.row.is_exported:
            return self.tr("Not in the SRT")
        return self.tr("✓ Checked") if shown.row.is_checked else self.tr("To check")

    def _describe_found(self, shown: ShownRow) -> str:
        row = shown.row
        if row.is_edited:
            return self.tr("Edited")
        names = {
            SubtitleStatus.MATCHED: self.tr("In order {0} %").format(round(row.similarity * 100)),
            SubtitleStatus.VARIED: self.tr("Variation"),
            SubtitleStatus.MOVED: self.tr("Moved {0} %").format(round(row.similarity * 100)),
            SubtitleStatus.ADDED: self.tr("Not in the script"),
            SubtitleStatus.REMOVED: self.tr("Not heard"),
            SubtitleStatus.SOUND_HEARD: self.tr("Heard as a line"),
            SubtitleStatus.SOUND_FOUND: self.tr("Sound found"),
            SubtitleStatus.SOUND_GUESSED: self.tr("Guessed"),
        }
        return names[row.status]

    def _explain_found(self, shown: ShownRow) -> str:
        explanations = {
            SubtitleStatus.MATCHED: self.tr(
                "Heard in the script's order; the percentage says how alike the words are."
            ),
            SubtitleStatus.VARIED: self.tr(
                "Said in other words than the script (its meaning is the dialog's): the words heard are shown, "
                "with the dialog's character."
            ),
            SubtitleStatus.MOVED: self.tr("Heard elsewhere than in the script: check its place."),
            SubtitleStatus.ADDED: self.tr("Heard but not in the script: the words heard are shown."),
            SubtitleStatus.REMOVED: self.tr("In the script but not heard: never in the SRT."),
            SubtitleStatus.SOUND_HEARD: self.tr("The speech to text wrote this sound as a short line."),
            SubtitleStatus.SOUND_FOUND: self.tr("Found by the sound models between the dialogs around it."),
            SubtitleStatus.SOUND_GUESSED: self.tr("Not found in the audio: put in the first silence. Check its time."),
        }
        return explanations[shown.row.status]

    # ----- Actions ----------------------------------------------------------------------

    def _add_row_actions(self, row_menu: QMenu, shown: ShownRow) -> None:
        row_index = shown.index
        row_menu.addSeparator()
        row_menu.addAction(self.tr("Edit text"), lambda: self.edit_text(row_index))
        join_action = row_menu.addAction(self.tr("Join with the next row"), lambda: self.join_requested.emit(row_index))
        join_action.setEnabled(row_index < len(self.rows) - 1)
        split_action = row_menu.addAction(
            self.tr("Split at the playhead"), lambda: self.split_requested.emit(row_index)
        )
        split_action.setEnabled(self._can_split(row_index))
        row_menu.addSeparator()
        row_menu.addAction(self.tr("Link to a script line…"), lambda: self.link_requested.emit(row_index))
        unlink_action = row_menu.addAction(
            self.tr("Unlink from the script"), lambda: self.unlink_requested.emit(row_index)
        )
        unlink_action.setEnabled(shown.row.script_line_index is not None)
        row_menu.addSeparator()
        row_menu.addAction(self.tr("Delete row"), lambda: self.delete_requested.emit(row_index))

    def _edit_time(self, shown: ShownRow, typed_text: str, is_start: bool) -> None:
        seconds = parse_time_code(typed_text)
        if seconds is None:
            self.set_rows_of(tuple(shown_row.row for shown_row in self.rows))  # the cell shows its time again
            return
        start_seconds = seconds if is_start else shown.row.start_seconds
        end_seconds = shown.row.end_seconds if is_start else seconds
        self.times_edited.emit(shown.index, start_seconds, end_seconds)

    def _edit_current_text(self) -> None:
        current_row = self.get_row_at(self.view.currentIndex())
        if current_row is not None:
            self.edit_text(current_row.index)

    def _toggle_selected_checks(self) -> None:
        selected_rows = self.behavior.list_selected_rows()
        if selected_rows:
            is_checked = not all(shown.row.is_checked for shown in selected_rows)
            self.checked_chosen.emit([shown.index for shown in selected_rows], is_checked)

    def _on_cell_clicked(self, proxy_index: QModelIndex) -> None:
        shown_row = self.get_row_at(proxy_index)
        if shown_row is not None and shown_row.row.status is not SubtitleStatus.REMOVED:
            self.seek_requested.emit(shown_row.row.start_seconds)
