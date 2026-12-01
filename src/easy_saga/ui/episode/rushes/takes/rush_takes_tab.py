"""Rushes ▸ Takes: every take of the rushes in a table, filtered on rush, character and kind, the chosen take played
below.

On top, the Rush list ("All rushes (612)", then each rush with its number of clips), the Character list ("All
characters", the characters of the chosen rush with their count, then "Not linked to a character": its clips linked
to no dialog) and the Kinds menu (`kind_filter_button.py`: several at once, Select all / Deselect all; "No kind" for
the clips not decided yet; "Not a take" unticked at first), with how many takes are shown.
The table (`takes_table.py`): Dialog, Character, Kind (a click on the cell or a right-click: the list of the kinds),
Score (the linking's similarity), Rush, Start; a right-click also moves or unlinks the take. A click on a row shows the
take under the table in its block (`clip_block.py`, the Characters tab's): listen, change its kind, text, times or
volume. Every edit goes through `clip_editing.py`, like in the Characters tab: shown
in the Rushes tab, saved.

It reads the Rushes tab's transcripts when shown, again when they change (else when next shown). The takes are listed
once; choosing a rush, a character or kinds only filters the table.
"""

from collections import Counter
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QMenu, QSplitter, QVBoxLayout, QWidget

from easy_saga.core.episode.rushes.character_takes import CharacterTake, list_rush_clips
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.ai_models import get_matching_settings
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M, apply_page_margins
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.common.audio_block import install_space_to_play
from easy_saga.ui.episode.rushes.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.clip_editing import ClipEditing
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab
from easy_saga.ui.episode.rushes.take_kind_presentation import ALL_KINDS_IN_MENU_ORDER
from easy_saga.ui.episode.rushes.takes.kind_filter_button import KindFilterButton
from easy_saga.ui.episode.rushes.takes.takes_table import NOT_LINKED, TakesTable, get_kind_text

FILTER_KINDS: tuple[TakeKind | None, ...] = (*ALL_KINDS_IN_MENU_ORDER, None)  # None: no kind yet
HIDDEN_AT_FIRST = frozenset({TakeKind.NOT_A_TAKE})  # talk between takes: unchecked until the user asks
_SPLITTER_SIZES = [420, 260]
_SPLITTER_STATE_SETTING = "rushes/takes_splitter_state"


class RushTakesTab(DockableArea):
    """All the takes, filtered."""

    def __init__(self, rushes_tab: RushesTab, selection: EpisodeSelection) -> None:
        super().__init__("rushes.takes", has_title_bar=False)
        self._rushes_tab = rushes_tab
        self._needs_refresh = True
        self._selection = selection
        self._is_dialog_to_follow = False  # chosen while this tab was hidden, or its takes not up to date
        self._shown_dialog_lines: tuple[DialogLine, ...] = ()  # the script's, as the takes were listed
        self._is_following_character = True  # until the user picks "All characters" (or "Not linked")
        self._takes: list[CharacterTake] = []
        self.clip_block: ClipBlock | None = None
        self.rush_combo, self.character_combo = QComboBox(), QComboBox()
        self.rush_combo.currentIndexChanged.connect(lambda _index: self._on_rush_chosen())
        self.character_combo.currentIndexChanged.connect(lambda _index: self._on_character_chosen())
        self.character_combo.activated.connect(lambda _index: self._on_character_picked())
        selection.character_changed.connect(lambda _character_name: self._follow_character())
        selection.dialog_changed.connect(lambda _dialog_line: self._on_dialog_chosen())
        self.rush_label, self.character_label, self.count_label = QLabel(), QLabel(), QLabel()
        set_text_role(self.count_label, "muted")
        self.kind_filter_button = KindFilterButton(FILTER_KINDS, get_kind_text)
        self.kind_filter_button.set_shown_kinds(set(FILTER_KINDS) - HIDDEN_AT_FIRST, is_users_choice=False)
        self.kind_filter_button.shown_kinds_changed.connect(lambda _kinds: self._apply_kind_filter())
        self.takes_table = TakesTable()
        self.takes_table.take_chosen.connect(lambda _take: self._show_chosen_take())
        self.takes_table.kinds_chosen.connect(self._on_kinds_chosen_in_table)
        self.takes_table.set_row_actions(self._add_take_actions)
        self.takes_table.set_shown_kinds(set(FILTER_KINDS) - HIDDEN_AT_FIRST)
        self.block_area = QWidget()
        self.block_layout = QVBoxLayout(self.block_area)
        self.block_layout.setContentsMargins(0, 0, 0, 0)
        self.hint_label = QLabel()
        set_text_role(self.hint_label, "muted")
        self.table_area = DockableArea("rushes.takes.table", content=self.takes_table)
        self.player_area = DockableArea("rushes.takes.player", content=self.block_area)
        self.clip_editing = ClipEditing(rushes_tab, self, lambda: [self.clip_block] if self.clip_block else [])
        self.clip_editing.clips_changed.connect(self.refresh)
        self._build_layout()
        rushes_tab.rushes_changed.connect(self._on_rushes_changed)
        rushes_tab.dialog_lines_changed.connect(self._on_rushes_changed)
        install_space_to_play(self)  # Space: the take shown below
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def refresh(self) -> None:
        """The takes again; the same rush, character and take stay chosen when still there."""
        self._needs_refresh = False
        self._show_takes()
        self._follow_dialog()

    def get_chosen_rush(self) -> str | None:
        """The rush whose takes are shown (None: every rush)."""
        return self.rush_combo.currentData()

    def get_chosen_speaker(self) -> str | None:
        """The character whose takes are shown (None: every character)."""
        return self.character_combo.currentData()

    def select_rush(self, rush_path: str | None) -> None:
        self.rush_combo.setCurrentIndex(max(0, self.rush_combo.findData(rush_path)))

    def select_character(self, speaker: str | None) -> None:
        self.character_combo.setCurrentIndex(max(0, self.character_combo.findData(speaker)))

    def set_shown_kinds(self, shown_kinds: set[TakeKind | None]) -> None:
        """Tick these kinds only in the kind menu (as the user would)."""
        self.kind_filter_button.set_shown_kinds(shown_kinds)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh_if_needed()

    def refresh_if_needed(self) -> None:
        if self._needs_refresh:
            self.refresh()
        self._follow_dialog()

    def retranslate(self) -> None:
        self.rush_label.setText(self.tr("Rush:"))
        self.character_label.setText(self.tr("Character:"))
        self.hint_label.setText(self.tr("Click a take to listen to it here."))
        self._show_count()

    def _show_takes(self) -> None:
        """List the takes of every rush, then show them through the chosen filters."""
        transcripts = self._rushes_tab.get_rush_transcripts()
        dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        self._takes = list_rush_clips(transcripts, dialog_lines, get_matching_settings())
        self._shown_dialog_lines = dialog_lines
        self.takes_table.show_takes(self._takes)
        self._fill_rush_combo()

    def _fill_rush_combo(self) -> None:
        """All rushes, then each rush (in the Rushes tab's order) with its number of takes."""
        rush_counts = Counter(take.rush_path for take in self._takes)
        rush_items = [(Path(path).name, path, rush_counts[path]) for path in self._rushes_tab.get_rush_paths()]
        _fill_combo(self.rush_combo, self.tr("All rushes ({0})").format(len(self._takes)), rush_items)
        self._on_rush_chosen()

    def _on_rush_chosen(self) -> None:
        """Only the rush's clips; the Character list is the rush's characters, then its clips linked to none."""
        self.takes_table.set_shown_rush(self.get_chosen_rush())
        rush_takes = self._list_rush_takes()
        speaker_counts = Counter(speaker for take in rush_takes for speaker in take.speakers)
        dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        speakers = dict.fromkeys(speaker for dialog_line in dialog_lines for speaker in dialog_line.speakers)
        character_items = [
            (speaker, speaker, speaker_counts[speaker]) for speaker in speakers if speaker in speaker_counts
        ]
        not_linked_count = sum(1 for take in rush_takes if not take.speakers)
        if not_linked_count:
            character_items.append((self.tr("Not linked to a character"), NOT_LINKED, not_linked_count))
        _fill_combo(self.character_combo, self.tr("All characters ({0})").format(len(rush_takes)), character_items)
        self._follow_character()
        self._on_character_chosen()

    def _on_character_picked(self) -> None:
        """The user picked a character (chosen in the whole episode), or stops following it ("All characters")."""
        speaker = self.get_chosen_speaker()
        self._is_following_character = speaker not in (None, NOT_LINKED)
        if self._is_following_character:
            self._selection.choose_character(speaker)

    def _follow_character(self) -> None:
        """The character chosen in the episode ("All characters" when the list does not have it)."""
        if self._is_following_character and self._selection.character_name:
            self.select_character(self._selection.character_name)

    def _on_dialog_chosen(self) -> None:
        """Chosen in any feature: its take is selected, now if the takes are on screen, else once they are."""
        self._is_dialog_to_follow = True
        if self.is_shown_anywhere():
            self._follow_dialog()

    def _follow_dialog(self) -> None:
        dialog_line = self._selection.dialog_line
        if not self._is_dialog_to_follow or self._shown_dialog_lines != self._rushes_tab.dialog_linking.dialog_lines:
            return  # nothing new, or the script has just changed: followed by the refresh to come
        self._is_dialog_to_follow = False
        if dialog_line is not None:
            self.takes_table.choose_dialog(dialog_line.line_index)

    def _on_character_chosen(self) -> None:
        self.takes_table.set_shown_speaker(self.get_chosen_speaker())
        self._keep_chosen_take()

    def _apply_kind_filter(self) -> None:
        self.takes_table.set_shown_kinds(self.kind_filter_button.get_shown_kinds())
        self._keep_chosen_take()

    def _keep_chosen_take(self) -> None:
        """The chosen take stays chosen when the filters still show it; the count of the rows shown."""
        chosen = self.takes_table.chosen_take
        self.takes_table.choose_clip((chosen.rush_path, chosen.row) if chosen is not None else None)
        self._show_count()

    def _list_rush_takes(self) -> list[CharacterTake]:
        rush_path = self.get_chosen_rush()
        return [take for take in self._takes if rush_path is None or take.rush_path == rush_path]

    def _show_count(self) -> None:
        """ "N of M takes": the rows the kinds show, of the chosen rush's and character's takes."""
        speaker = self.get_chosen_speaker()
        chosen_takes = [take for take in self._list_rush_takes() if _is_takes_character(take, speaker)]
        self.count_label.setText(self.tr("{0} of {1} takes").format(self.takes_table.count_shown(), len(chosen_takes)))

    def _show_chosen_take(self) -> None:
        """The chosen row's take in its block under the table (none: a hint)."""
        if self.clip_block is not None:
            self.clip_block.release()
            self.clip_block.hide()
            self.clip_block.deleteLater()
        take = self.takes_table.chosen_take
        self.clip_block = self.clip_editing.build_clip_block(Path(take.rush_path), take.row) if take else None
        self.hint_label.setVisible(self.clip_block is None)
        if self.clip_block is not None:
            self.clip_block.kind_chosen.connect(lambda _kind: self._show_takes())  # the row's kind
            self.block_layout.insertWidget(0, self.clip_block)

    def _on_kinds_chosen_in_table(self, takes: list[CharacterTake], take_kind: TakeKind | None) -> None:
        self.clip_editing.set_kinds(_list_clips(takes), take_kind)
        self._show_takes()
        chosen = self.takes_table.chosen_take
        if chosen is not None and any((chosen.rush_path, chosen.row) == (take.rush_path, take.row) for take in takes):
            self._show_chosen_take()  # the block shows the new kind

    def _add_take_actions(self, take_menu: QMenu, take: CharacterTake) -> None:
        """A take's right-click menu, after its Kind list: link it elsewhere (one take) or unlink the takes, as in its
        player. Several takes selected, the clicked one among them: Unlink acts on all of them."""
        takes = self.takes_table.list_takes_to_change(take)
        move_action = take_menu.addAction(self.tr("Move to another line…"))
        move_action.setEnabled(len(takes) == 1)
        if len(takes) > 1:
            move_action.setToolTip(self.tr("Select one take: each take needs its own line"))
        move_action.triggered.connect(lambda: self.clip_editing.move_clip(Path(take.rush_path), take.row, take.text))
        unlink_action = take_menu.addAction(self.tr("Unlink"))
        unlink_action.setEnabled(any(listed_take.dialog_line is not None for listed_take in takes))
        unlink_action.triggered.connect(lambda: self.clip_editing.unlink_clips(_list_clips(takes)))

    def _build_layout(self) -> None:
        top_layout = QHBoxLayout()
        top_layout.addWidget(self.rush_label)
        top_layout.addWidget(self.rush_combo)
        top_layout.addSpacing(SPACING_M)
        top_layout.addWidget(self.character_label)
        top_layout.addWidget(self.character_combo)
        top_layout.addSpacing(SPACING_M)
        top_layout.addSpacing(SPACING_M)
        top_layout.addWidget(self.kind_filter_button)
        top_layout.addStretch()
        top_layout.addWidget(self.count_label)
        main_splitter = QSplitter(Qt.Orientation.Vertical)
        main_splitter.addWidget(self.table_area.home)
        main_splitter.addWidget(self.player_area.home)
        remember_splitter_sizes(main_splitter, _SPLITTER_STATE_SETTING, _SPLITTER_SIZES)
        self.block_layout.addWidget(self.hint_label)
        self.block_layout.addStretch()
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addLayout(top_layout)
        tab_layout.addWidget(main_splitter, stretch=1)

    def _on_rushes_changed(self) -> None:
        if self.clip_editing.is_writing:
            return  # an edit made here: shown already
        self._needs_refresh = True
        if self.is_shown_anywhere():
            self.refresh()


def _fill_combo(combo: QComboBox, all_text: str, items: list[tuple[str, str, int]]) -> None:
    """ "All …" (data None), then each (name, data, count) as "name (count)"; the chosen data stays chosen when still
    there, else "All …". No signal: the caller applies the choice."""
    chosen_data = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    combo.addItem(all_text, None)
    for name, data, count in items:
        combo.addItem(f"{name} ({count})", data)
    combo.setCurrentIndex(max(0, combo.findData(chosen_data)) if chosen_data is not None else 0)
    combo.blockSignals(False)


def _is_takes_character(take: CharacterTake, speaker: str | None) -> bool:
    """The take is shown for this Character choice (None: all; `NOT_LINKED`: linked to no character)."""
    if speaker == NOT_LINKED:
        return not take.speakers
    return speaker is None or speaker in take.speakers


def _list_clips(takes: list[CharacterTake]) -> list[tuple[Path, int]]:
    return [(Path(take.rush_path), take.row) for take in takes]
