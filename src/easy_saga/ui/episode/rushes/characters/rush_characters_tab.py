"""Rushes ▸ Characters: the characters, the chosen one's dialogs with their number of takes, and the takes of the
chosen dialog as clip blocks (listen, set the kind, correct the text, unlink).

Built like Script ▸ Characters: the lists on the left (`character_dialog_lists.py`), a column of folding sections on
the right (`clip_takes_panel.py`: the takes, the similar clips). It reads and writes the Rushes tab's transcripts:
an edit made here goes through `RushesTab.set_transcript`, so it is shown there too and saved.
A dialog without a take shows its possible takes (`new_clip_linking.list_possible_takes`): single clips, and lines
that seem to be one take once joined; Play plays the passage in its rush, Link here joins the lines and links them.
"""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QSplitter, QVBoxLayout

from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.core.episode.rushes.dialog_matching import ClipPlace, list_takes_by_dialog
from easy_saga.core.episode.rushes.new_clip_linking import SplitTake, find_split_takes, list_possible_takes
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_transcript import (
    RushTranscript,
    resolve_clip_link,
)
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.audio_block import install_space_to_play
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.rushes.characters.character_dialog_lists import CharacterDialogLists
from easy_saga.ui.episode.rushes.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.clip_editing import ClipEditing
from easy_saga.ui.episode.rushes.characters.clip_takes_panel import ClipTakesPanel, DialogTakes
from easy_saga.ui.episode.rushes.characters.similar_clips_table import SimilarClipRow
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab
from easy_saga.ui.episode.rushes.take_kind_presentation import format_dialog_label

_SPLITTER_SIZES = [650, 450]  # as Script ▸ Characters


class RushCharactersTab(DockableArea):
    """The takes of each dialog of the script, by character."""

    def __init__(self, rushes_tab: RushesTab, selection: EpisodeSelection) -> None:
        super().__init__("rushes.characters", has_title_bar=False)
        self._rushes_tab = rushes_tab
        self._dialog_lines: tuple[DialogLine, ...] = ()
        self._takes_by_dialog: dict[int, list[ClipPlace]] = {}
        self._clips_by_dialog: dict[int, list[ClipPlace]] = {}
        self._needs_refresh = True
        self._selection = selection
        self._takes_shown_of: tuple[DialogLine, ...] = ()
        self._are_takes_stale = False  # another dialog was chosen while this tab and its parts were hidden
        # The split takes of each rush, for the transcripts they were found in (found again when those change).
        self._split_takes_found_in: tuple[RushTranscript, ...] = ()
        self._split_takes_by_path: dict[str, list[SplitTake]] = {}
        self.dialog_lists = CharacterDialogLists(selection)
        selection.dialogs_changed.connect(lambda _dialogs: self._on_dialogs_chosen())
        self.takes_panel = ClipTakesPanel(self._build_clip_block)
        self.clip_editing = ClipEditing(rushes_tab, self, lambda: self.takes_panel.clip_blocks)
        self.clip_editing.clips_changed.connect(self.refresh)
        self.takes_panel.similar_clips_table.link_here_requested.connect(self._link_here)
        self.takes_panel.similar_clips_table.play_requested.connect(self._play_passage)
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.addWidget(self.dialog_lists)
        self.takes_area = DockableArea("rushes.characters.takes", content=self.takes_panel)
        main_splitter.addWidget(self.takes_area.home)
        remember_splitter_sizes(main_splitter, "rushes/characters_splitter_state", _SPLITTER_SIZES)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(main_splitter)
        rushes_tab.rushes_changed.connect(self._on_rushes_changed)
        rushes_tab.dialog_lines_changed.connect(self._on_rushes_changed)
        install_space_to_play(self)  # Space: the take used last

    def refresh(self) -> None:
        """Count the takes again and show the same character and dialog (if they are still there)."""
        self._needs_refresh = False
        self._dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        transcripts = self._rushes_tab.get_rush_transcripts()
        self._takes_by_dialog = list_takes_by_dialog(transcripts, self._dialog_lines)
        # The clip blocks also show a dialog's improvisations (not counted as takes), in recording order.
        self._clips_by_dialog = list_takes_by_dialog(transcripts, self._dialog_lines, is_improvisation_included=True)
        self.dialog_lists.set_dialogs(self._dialog_lines, self._takes_by_dialog)
        self._show_chosen_takes()

    def count_characters(self) -> int:
        """Characters who have dialogs (the count on the feature's Characters button)."""
        dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        return len({speaker for dialog_line in dialog_lines for speaker in dialog_line.speakers})

    def select_character(self, speaker: str) -> None:
        self.dialog_lists.select_character(speaker)

    def choose_dialog(self, row: int) -> None:
        """Show the takes of the dialog on this row of the dialogs list."""
        self.dialog_lists.choose_dialog_at(row)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh_if_needed()

    def refresh_if_needed(self) -> None:
        if self._needs_refresh:
            self.refresh()
        elif self._are_takes_stale:
            self._show_chosen_takes()

    # ----- Takes ----------------------------------------------------------------------

    def _on_dialogs_chosen(self) -> None:
        """Chosen in any feature: their takes, now if they are on screen, else once they are."""
        if self._selection.dialogs == self._takes_shown_of and not self._are_takes_stale:
            return  # only what leads changed
        self._are_takes_stale = True
        if self.is_shown_anywhere():
            self.refresh_if_needed()

    def _show_chosen_takes(self) -> None:
        dialogs = self._selection.dialogs
        self._are_takes_stale = False
        if not set(self._dialog_lines).issuperset(dialogs):
            if set(self._rushes_tab.dialog_linking.dialog_lines).issuperset(dialogs):
                return  # the script has just changed: shown by the refresh that follows
            dialogs = ()
        self._takes_shown_of = dialogs
        self.takes_panel.show_takes(
            [
                DialogTakes(
                    format_dialog_label(dialog_line), tuple(self._clips_by_dialog.get(dialog_line.line_index, ()))
                )
                for dialog_line in dialogs
            ]
        )
        self.takes_panel.set_similar_clips(self._list_similar_clips(dialogs[0]) if len(dialogs) == 1 else [])

    def _list_similar_clips(self, dialog_line: DialogLine) -> list[SimilarClipRow]:
        """The possible takes of `dialog_line` (clips close to it, lines to join), with the dialog each is linked to."""
        transcripts = self._rushes_tab.get_rush_transcripts()
        transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
        dialog_texts = {other_line.line_index: other_line.text for other_line in self._dialog_lines}
        dialogs_by_index = {other_line.line_index: other_line for other_line in self._dialog_lines}
        similar_clips = []
        for possible_take in list_possible_takes(
            dialog_line, transcripts, self._get_split_takes(transcripts), self._dialog_lines
        ):
            transcript = transcripts_by_path[possible_take.rush_path]
            rows = range(possible_take.first_row, possible_take.last_row + 1)
            clip_link = transcript.clip_marks[possible_take.first_row].link
            linked_index = resolve_clip_link(clip_link, dialog_texts) if clip_link is not None else None
            linked_label = format_dialog_label(dialogs_by_index[linked_index]) if linked_index is not None else ""
            similar_clips.append(
                SimilarClipRow(
                    possible_take.rush_path,
                    possible_take.first_row,
                    possible_take.last_row,
                    transcript.segments[rows[0]].start_seconds,
                    transcript.segments[rows[-1]].end_seconds,
                    " + ".join(transcript.segments[row].text for row in rows),
                    possible_take.similarity,
                    linked_label,
                )
            )
        return similar_clips

    def _get_split_takes(self, transcripts: tuple[RushTranscript, ...]) -> dict[str, list[SplitTake]]:
        """The lines of each rush that seem to be one take (found once for these transcripts)."""
        if transcripts != self._split_takes_found_in:
            self._split_takes_found_in = transcripts
            self._split_takes_by_path = {
                transcript.rush_path: find_split_takes(transcript, self._dialog_lines) for transcript in transcripts
            }
        return self._split_takes_by_path

    def _link_here(self, rush_path: str, first_row: int, last_row: int) -> None:
        """Link here: the similar clip (the lines joined first) becomes a take of the chosen dialog."""
        if self._selection.dialog_line is not None:
            self.clip_editing.link_clip(Path(rush_path), first_row, self._selection.dialog_line, last_row)

    def _play_passage(self, rush_path: str, start_seconds: float, end_seconds: float) -> None:
        """Play a possible take in its rush (the clip blocks of the takes stop)."""
        rush_block = self._rushes_tab.find_block(Path(rush_path))
        if rush_block is None:
            return
        for clip_block in self.takes_panel.clip_blocks:
            clip_block.pause()
        rush_block.play_clip(start_seconds, end_seconds)

    def _build_clip_block(self, rush_path: str, row: int) -> ClipBlock | None:
        return self.clip_editing.build_clip_block(Path(rush_path), row)

    def _on_rushes_changed(self) -> None:
        if self.clip_editing.is_writing:
            return
        self._needs_refresh = True
        if self.is_shown_anywhere():
            self.refresh()
