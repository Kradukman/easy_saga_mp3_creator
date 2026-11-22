"""The voices of a rush, in its block: where their search stands, and one row per voice once found.

A row: "Voice 1 · 212 clips · Luc, Yoda" (a click on a name goes to that character's next clip of the voice, as a
click on a name in Script's navigator), ▶ (hear the voice: each click plays another of its clips) and
Plays / Outtakes: a voice that is not playing (the director reading the cues) is set aside for this rush only.
Every voice starts as playing, so two actors on one microphone keep working as before.
Under the rows, "Similar voices": pairs of voices that may be one person (the grouping split an actor in two), to
merge or to keep apart, like the similar names of Script ▸ Characters.
The panel only shows and asks: the block and the tab apply the choices.
"""

import html

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.rushes.dialog_matching import count_takes_by_speaker
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, list_voices
from easy_saga.core.episode.rushes.voice_merging import find_similar_voice_pairs
from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M, SPACING_S
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.similar_voices_panel import SimilarVoicesPanel

MODEL_NEEDED, NOT_FOUND, WAITING, FINDING, STOPPED, DONE = (
    "model_needed",
    "not_found",
    "waiting",
    "finding",
    "stopped",
    "done",
)
_RUNNING_STATES = (WAITING, FINDING)
_SHOWN_CHARACTERS = 3  # names in a voice's row; the others are counted ("+2")
_PLAYS_BUTTON, _OUTTAKES_BUTTON = 0, 1
_MORE_CHARACTERS_LINK = "more"


class RushVoicesPanel(QWidget):
    """The search of a rush's voices, and the user's choice for each voice."""

    find_requested = Signal()
    cancel_requested = Signal()
    settings_requested = Signal()  # the link to Tools > Rush analysis… (to download the voice model)
    outtakes_chosen = Signal(int, bool)  # (voice, its clips are outtakes)
    play_requested = Signal(int)  # voice: play one of its clips
    character_requested = Signal(int, str)  # (voice, character): go to the character's next clip of that voice
    voices_merge_requested = Signal(int, int)  # (merged voice, kept voice): one person
    voices_said_different = Signal(int, int)  # two people: not proposed again

    def __init__(self) -> None:
        super().__init__()
        self.state = ""
        self._percent_done = 0
        self._error_message = ""
        self._transcript: RushTranscript | None = None
        self._dialog_lines: tuple[DialogLine, ...] = ()
        self.voice_rows: dict[int, _VoiceRow] = {}
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        set_text_role(self.status_label, "muted")
        self.status_label.linkActivated.connect(lambda _link: self.settings_requested.emit())
        self.action_button = QPushButton()
        self.action_button.clicked.connect(self._on_action_clicked)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(False)  # the status says the percentage
        self.rows_layout = QGridLayout()
        self.rows_layout.setHorizontalSpacing(SPACING_M)
        self.rows_layout.setVerticalSpacing(0)
        self.similar_voices_panel = SimilarVoicesPanel()
        self.similar_voices_panel.voices_merge_requested.connect(self.voices_merge_requested)
        self.similar_voices_panel.voices_said_different.connect(self.voices_said_different)
        self.similar_voices_section = CollapsibleSection(self.similar_voices_panel)
        self._build_layout()
        self._show_state("")
        follow_changes(self, on_language_change=self.retranslate)

    def show_voices(self, transcript: RushTranscript | None, dialog_lines: tuple[DialogLine, ...]) -> None:
        """The rush's transcript as it is now (None: none yet, or one is being made): its voices, if found."""
        self._transcript = transcript if transcript is not None and transcript.segments else None
        self._dialog_lines = dialog_lines
        if self.state in _RUNNING_STATES:
            return  # the result will come
        if self._transcript is None:
            self._show_state("")
        elif self.state not in (MODEL_NEEDED, STOPPED) or list_voices(self._transcript):
            self._show_state(DONE if list_voices(self._transcript) else NOT_FOUND)
        else:
            self._show_state(self.state)

    def show_model_needed(self) -> None:
        self._show_state(MODEL_NEEDED)

    def show_waiting(self) -> None:
        self._show_state(WAITING)

    def show_finding(self, percent_done: int) -> None:
        self._percent_done = percent_done
        self.progress_bar.setValue(percent_done)
        self._show_state(FINDING)

    def show_stopped(self, error_message: str = "") -> None:
        """Cancelled ("") or failed: Find the voices starts again."""
        self._error_message = error_message
        self._show_state(STOPPED)

    def end_search(self) -> None:
        """The search is over (its result is in the transcript, or was dropped): show the transcript's voices."""
        self.state = ""
        self.show_voices(self._transcript, self._dialog_lines)

    def retranslate(self) -> None:
        self.status_label.setText(self._get_status_text())
        self.action_button.setText(self._get_action_text())
        self.action_button.setVisible(bool(self.action_button.text()))
        self.action_button.setEnabled(self.state != MODEL_NEEDED)
        if self.state == DONE:
            self.action_button.setToolTip(self.tr("Find the voices again: every voice plays again"))
        else:
            self.action_button.setToolTip("")
        for voice_row in self.voice_rows.values():
            voice_row.retranslate()
        self.similar_voices_section.set_title(
            self.tr("Similar voices ({0})").format(self.similar_voices_panel.pair_count())
        )

    def _show_state(self, state: str) -> None:
        self.state = state
        self.setVisible(bool(state))
        self.progress_bar.setVisible(state == FINDING)
        self._show_voice_rows()
        self.retranslate()

    def _show_voice_rows(self) -> None:
        """A row per voice, when there are two or more (one voice: nothing to decide)."""
        voices = list_voices(self._transcript) if self._transcript is not None and self.state == DONE else ()
        if len(voices) < 2:
            voices = ()
        for voice in set(self.voice_rows) - set(voices):
            self.voice_rows.pop(voice).remove_from(self.rows_layout)
        for row_index, voice in enumerate(voices):
            if voice not in self.voice_rows:
                self.voice_rows[voice] = _VoiceRow(self, voice)
                self.voice_rows[voice].add_to(self.rows_layout, row_index)
            self.voice_rows[voice].show_voice(self._transcript, self._dialog_lines)
        self.similar_voices_section.setVisible(bool(voices))
        if voices:
            self.similar_voices_panel.set_pairs(find_similar_voice_pairs(self._transcript, self._dialog_lines))

    def _get_status_text(self) -> str:
        if self.state == MODEL_NEEDED:
            return self.tr('Voice model not downloaded: <a href="voices">Tools ▸ Rush analysis…</a>')
        if self.state == NOT_FOUND:
            return self.tr("Voices not looked for yet")
        if self.state == WAITING:
            return self.tr("Waiting to find the voices (another rush is analysed)")
        if self.state == FINDING:
            return self.tr("Finding the voices… {0} %").format(self._percent_done)
        if self.state == STOPPED:
            if self._error_message:
                return self.tr("Finding the voices failed: {0}").format(self._error_message)
            return self.tr("Finding the voices cancelled")
        if self.state == DONE:
            voice_count = len(list_voices(self._transcript)) if self._transcript is not None else 0
            if voice_count < 2:
                return self.tr("One voice in this rush")
            return self.tr(
                "{0} voices in this rush: set aside as outtakes the clips of a voice that is not playing"
            ).format(voice_count)
        return ""

    def _get_action_text(self) -> str:
        if self.state in _RUNNING_STATES:
            return self.tr("Cancel")
        if self.state in (MODEL_NEEDED, NOT_FOUND, STOPPED):
            return self.tr("Find the voices")
        if self.state == DONE:
            return self.tr("Find again")
        return ""

    def _on_action_clicked(self) -> None:
        if self.state in _RUNNING_STATES:
            self.cancel_requested.emit()
        else:
            self.find_requested.emit()

    def _build_layout(self) -> None:
        status_layout = QHBoxLayout()
        status_layout.setSpacing(SPACING_S)
        status_layout.addWidget(self.status_label, stretch=1)
        status_layout.addWidget(self.action_button)
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(SPACING_S)
        panel_layout.addLayout(status_layout)
        panel_layout.addWidget(self.progress_bar)
        panel_layout.addLayout(self.rows_layout)
        panel_layout.addWidget(self.similar_voices_section)


class _VoiceRow(QObject):
    """The widgets of one voice in the panel's grid: what it says, ▶, Plays / Outtakes."""

    def __init__(self, panel: RushVoicesPanel, voice: int) -> None:
        super().__init__(panel)
        self.voice = voice
        self._clip_count = 0
        self._speakers: list[tuple[str, int]] = []
        self.description_label = QLabel()
        self.description_label.setTextFormat(Qt.TextFormat.RichText)
        self.description_label.linkActivated.connect(self._on_name_clicked)
        self.play_button = QToolButton()
        self.play_button.setText("▶")
        self.play_button.setAutoRaise(True)
        self.play_button.clicked.connect(lambda: panel.play_requested.emit(voice))
        self.choice_buttons = QButtonGroup(panel)
        for button_id in (_PLAYS_BUTTON, _OUTTAKES_BUTTON):
            choice_button = QToolButton()
            choice_button.setCheckable(True)
            choice_button.setAutoRaise(True)
            self.choice_buttons.addButton(choice_button, button_id)
        self.choice_buttons.idClicked.connect(
            lambda button_id: panel.outtakes_chosen.emit(voice, button_id == _OUTTAKES_BUTTON)
        )

    def add_to(self, grid_layout: QGridLayout, row_index: int) -> None:
        grid_layout.addWidget(self.play_button, row_index, 0)
        grid_layout.addWidget(self.description_label, row_index, 1)
        choices_layout = QHBoxLayout()
        choices_layout.setSpacing(0)
        for choice_button in self.choice_buttons.buttons():
            choices_layout.addWidget(choice_button)
        grid_layout.addLayout(choices_layout, row_index, 2, Qt.AlignmentFlag.AlignRight)
        grid_layout.setColumnStretch(1, 1)

    def remove_from(self, grid_layout: QGridLayout) -> None:
        for widget in (self.play_button, self.description_label, *self.choice_buttons.buttons()):
            grid_layout.removeWidget(widget)
            widget.hide()  # gone at once: the deletion waits for the event loop
            widget.deleteLater()
        self.deleteLater()

    def show_voice(self, transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]) -> None:
        self._clip_count = sum(1 for clip_marks in transcript.clip_marks if clip_marks.voice == self.voice)
        self._speakers = count_takes_by_speaker(transcript, dialog_lines, self.voice)
        is_outtake_voice = self.voice in transcript.outtake_voices
        self.choice_buttons.button(_OUTTAKES_BUTTON if is_outtake_voice else _PLAYS_BUTTON).setChecked(True)
        set_text_role(self.description_label, "muted" if is_outtake_voice else "")
        self.description_label.style().unpolish(self.description_label)  # the new role is read again
        self.description_label.style().polish(self.description_label)
        self.retranslate()

    def retranslate(self) -> None:
        clip_count_text = self.tr("1 clip") if self._clip_count == 1 else self.tr("{0} clips").format(self._clip_count)
        description_parts = [self.tr("Voice {0}").format(self.voice), clip_count_text]
        description_parts = [html.escape(part) for part in description_parts]
        if self._speakers:
            name_links = [
                f'<a href="{speaker_index}">{html.escape(speaker)}</a>'
                for speaker_index, (speaker, _take_count) in enumerate(self._speakers[:_SHOWN_CHARACTERS])
            ]
            hidden_count = len(self._speakers) - _SHOWN_CHARACTERS
            if hidden_count > 0:
                name_links.append(f'<a href="{_MORE_CHARACTERS_LINK}">+{hidden_count}</a>')
            description_parts.append(", ".join(name_links))
        self.description_label.setText(" · ".join(description_parts))
        self.description_label.setToolTip(
            self.tr("Click a character to go through its clips") if self._speakers else ""
        )
        self.play_button.setToolTip(self.tr("Hear this voice: each click plays another of its clips"))
        self.choice_buttons.button(_PLAYS_BUTTON).setText(self.tr("Plays"))
        self.choice_buttons.button(_PLAYS_BUTTON).setToolTip(
            self.tr("This voice plays characters: its clips are takes")
        )
        self.choice_buttons.button(_OUTTAKES_BUTTON).setText(self.tr("Outtakes"))
        self.choice_buttons.button(_OUTTAKES_BUTTON).setToolTip(
            self.tr("This voice is not playing in this rush (e.g. the director): its clips are kept apart, never takes")
        )

    def _on_name_clicked(self, link: str) -> None:
        """A name: its next clip; "+N": a menu of the other names."""
        if link != _MORE_CHARACTERS_LINK:
            self._request_character(self._speakers[int(link)][0])
            return
        names_menu = QMenu(self.description_label)
        for speaker, _take_count in self._speakers[_SHOWN_CHARACTERS:]:
            names_menu.addAction(speaker, lambda chosen=speaker: self._request_character(chosen))
        names_menu.exec(QCursor.pos())
        names_menu.deleteLater()

    def _request_character(self, speaker: str) -> None:
        self.parent().character_requested.emit(self.voice, speaker)
