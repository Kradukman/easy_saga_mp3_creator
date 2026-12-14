"""The takes of the rushes in Rushes ▸ Takes: Dialog, Character, Kind, Score, Rush, Start, one row per take.

A `DataTable` (`ui/common/tables/`), like every table of the app. A clip linked to no dialog shows what it says, in
italics, with no character nor score. In dialog order at first (a click on a header sorts by that column). The kind
is re-assigned like in the Rushes tab: a click on the Kind cell opens the list of the kinds (with their color dots),
also in the right-click menu (`kinds_chosen`: the tab applies it). Several takes can be selected (Shift, Cmd/Ctrl-
click): a kind picked on one of them goes to all of them. A kind found by the linking is in italics, the
user's in plain text. The rows are filtered on rush (`set_shown_rush`), character (`set_shown_speaker`) and kind
(`set_shown_kinds`, several at once), and on the chosen dialogs (`set_shown_dialogs`).
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from easy_saga.audio.time_code import format_time_code
from easy_saga.core.common.text_folding import slice_words
from easy_saga.core.episode.rushes.character_takes import CharacterTake
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.data_table import DataTable, RowMenuExtender
from easy_saga.ui.common.tables.table_column import ColumnChoices, TableColumn
from easy_saga.ui.common.take_colors import get_take_colors_notifier
from easy_saga.ui.common.take_kind_presentation import (
    ALL_KINDS_IN_MENU_ORDER,
    get_take_kind_icon,
    get_take_kind_name,
    list_kind_choices,
)

DIALOG_COLUMN, CHARACTER_COLUMN, KIND_COLUMN, SCORE_COLUMN, RUSH_COLUMN, START_COLUMN = range(6)
NOT_LINKED = "\x00not linked"  # `set_shown_speaker`: the clips linked to no dialog (never a character's name)
_RIGHT_ALIGNED = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def get_kind_text(take_kind: TakeKind | None) -> str:
    """The translated name of a take kind ("No kind" for None)."""
    return get_take_kind_name(take_kind) if take_kind is not None else QApplication.translate("TakesTable", "No kind")


class TakesTable(QWidget):
    """The takes of the rushes, one row per take, filtered by kind, rush and character."""

    take_chosen = Signal(object)  # CharacterTake, or None: another clip chosen
    kinds_chosen = Signal(list, object)  # list[CharacterTake], TakeKind or None

    def __init__(self) -> None:
        super().__init__()
        self._shown_kinds: set[TakeKind | None] = {None, *ALL_KINDS_IN_MENU_ORDER}
        self._shown_rush_path: str | None = None
        self._shown_speaker: str | None = None
        self._shown_dialogs: frozenset[int] | None = None
        self.data_table = DataTable(self._build_columns(), _get_clip, is_multi_select=True)
        self.data_table.row_chosen.connect(self.take_chosen)
        self.takes_view, self.proxy_model = self.data_table.view, self.data_table.proxy_model
        table_layout = QVBoxLayout(self)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.addWidget(self.data_table)
        self._name_table()
        follow_changes(self, on_language_change=self.retranslate)
        get_take_colors_notifier().colors_changed.connect(self.takes_view.viewport().update)  # the kinds' dots

    def retranslate(self) -> None:
        self.data_table.retranslate()
        self._name_table()

    def _name_table(self) -> None:
        self.data_table.setAccessibleName(self.tr("Takes"))

    @property
    def chosen_take(self) -> CharacterTake | None:
        """The take of the chosen row, or None."""
        return self.data_table.chosen_row

    def set_row_actions(self, add_row_actions: RowMenuExtender) -> None:
        """The tab's actions in a take's right-click menu (after the Kind list)."""
        self.data_table.add_row_actions = add_row_actions

    def list_takes_to_change(self, clicked_take: CharacterTake) -> list[CharacterTake]:
        """The selected takes when `clicked_take` is among them, else it alone."""
        return self.data_table.behavior.list_rows_to_change(clicked_take)

    def show_takes(self, takes: list[CharacterTake]) -> None:
        """These takes (in dialog order); the chosen take stays chosen when it is still there (same clip)."""
        self.data_table.set_rows(takes)

    def set_shown_kinds(self, shown_kinds: set[TakeKind | None]) -> None:
        """Only the takes of these kinds (None: the takes with no kind)."""
        self._shown_kinds = set(shown_kinds)
        self._apply_filters()

    def set_shown_rush(self, rush_path: str | None) -> None:
        """Only the takes of this rush (None: of every rush)."""
        self._shown_rush_path = rush_path
        self._apply_filters()

    def set_shown_speaker(self, speaker: str | None) -> None:
        """Only the takes of this character (None: of every character; `NOT_LINKED`: the clips of none)."""
        self._shown_speaker = speaker
        self._apply_filters()

    def set_shown_dialogs(self, line_indexes: frozenset[int] | None) -> None:
        """Only the takes of these dialogs, by their first line (None: of every dialog, or of none)."""
        if line_indexes != self._shown_dialogs:
            self._shown_dialogs = line_indexes
            self._apply_filters()

    def count_shown(self) -> int:
        """The number of takes shown."""
        return self.data_table.count_shown()

    def choose_clip(self, clip: tuple[str, int] | None) -> None:
        """Select the row of this clip (rush path, row); nothing chosen when it is not shown."""
        self.data_table.choose_row_by_key(clip)

    def choose_take_of(self, line_indexes: frozenset[int]) -> None:
        """Select the first take shown of these dialogs (nothing chosen without one); a chosen take of them stays."""
        if self.chosen_take is not None and _is_take_of(self.chosen_take, line_indexes):
            return
        shown_takes = (
            self.data_table.get_row_at(self.proxy_model.index(row, DIALOG_COLUMN)) for row in range(self.count_shown())
        )
        self.choose_clip(next((_get_clip(take) for take in shown_takes if _is_take_of(take, line_indexes)), None))

    def list_shown_rows(self) -> list[list[str]]:
        """The texts of the rows shown (filtered, sorted): what the user sees, for tests."""
        return self.data_table.list_shown_rows()

    def _apply_filters(self) -> None:
        self.data_table.set_row_filter(self._is_shown)

    def _is_shown(self, take: CharacterTake) -> bool:
        if take.kind not in self._shown_kinds:
            return False
        if self._shown_rush_path is not None and take.rush_path != self._shown_rush_path:
            return False
        if self._shown_dialogs is not None and not _is_take_of(take, self._shown_dialogs):
            return False
        if self._shown_speaker == NOT_LINKED:
            return not take.speakers
        return self._shown_speaker is None or self._shown_speaker in take.speakers

    def _build_columns(self) -> list[TableColumn]:
        kind_choices = ColumnChoices(
            title=lambda: self.tr("Kind"),
            list_choices=lambda take: list_kind_choices(take.kind),
            choose_rows=lambda takes, take_kind: self.kinds_chosen.emit(takes, take_kind),
        )
        return [
            TableColumn(
                lambda: self.tr("Dialog"),
                _get_dialog_text,
                sort_value=lambda take: _get_dialog_text(take).casefold(),
                tooltip=self._describe_dialog,
                is_italic=lambda take: take.dialog_line is None,
                width_cap=520,
                is_wrappable=True,
            ),
            TableColumn(
                lambda: self.tr("Character"),
                lambda take: take.speaker or "",
                is_italic=lambda take: take.is_speaker_from_voice,
                tooltip=lambda take: self.tr("Found from its voice") if take.is_speaker_from_voice else "",
            ),
            TableColumn(
                lambda: self.tr("Kind"),
                lambda take: get_kind_text(take.kind),
                tooltip=lambda take: self.tr("The kind of this take (click to change it)"),
                is_italic=lambda take: not take.is_kind_set_by_user,
                icon=lambda take: get_take_kind_icon(take.kind),
                choices=kind_choices,
            ),
            TableColumn(
                lambda: self.tr("Score"),
                lambda take: f"{round(take.similarity * 100)} %" if take.similarity is not None else "",
                sort_value=lambda take: take.similarity if take.similarity is not None else -1.0,
                tooltip=lambda take: self.tr("How alike the take and its dialog are (the linking's score)"),
                alignment=_RIGHT_ALIGNED,
            ),
            TableColumn(
                lambda: self.tr("Rush"),
                lambda take: take.rush_path.replace("\\", "/").rsplit("/", 1)[-1],
                sort_value=lambda take: (take.rush_path, take.start_seconds),
                tooltip=lambda take: take.rush_path,
            ),
            TableColumn(
                lambda: self.tr("Start"),
                lambda take: format_time_code(take.start_seconds),
                sort_value=lambda take: take.start_seconds,
            ),
        ]

    def _describe_dialog(self, take: CharacterTake) -> str:
        if take.dialog_line is None:
            return self.tr("Linked to no dialog. The clip says:\n{0}").format(take.text)
        return f"{take.dialog_line.scene_title}\n{take.dialog_line.text}\n\n{take.text}".strip()


def _get_dialog_text(take: CharacterTake) -> str:
    """The dialog the take is linked to (its part's words only, for a take of a part); for a clip linked to none, what
    it says (in italics)."""
    if take.dialog_line is None:
        return take.text
    return slice_words(take.dialog_line.text, *take.part) if take.part is not None else take.dialog_line.text


def _is_take_of(take: CharacterTake, line_indexes: frozenset[int]) -> bool:
    return take.dialog_line is not None and take.dialog_line.line_index in line_indexes


def _get_clip(take: CharacterTake) -> tuple[str, int]:
    return take.rush_path, take.row
