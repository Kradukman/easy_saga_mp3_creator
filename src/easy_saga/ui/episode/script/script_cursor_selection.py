"""The cursor and the selection in the script's text choose the episode's dialogs and sounds
(`EpisodeSelection`).

On what the user does only (a click, a key, a line shown from a list): a script loaded or written again moves the cursor
without choosing. A moment after the last one, so holding an arrow key stays instant. While typing, the lines known are
those of before: the dialog is chosen once the script is analyzed again. The text never follows the selection.
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, Qt, QTimer

from easy_saga.core.episode.rushes.script_dialogs import DialogLine, find_dialog_in_speech
from easy_saga.ui.episode.script.script_line_selection import list_selected_lines

if TYPE_CHECKING:
    from easy_saga.ui.episode.script.script_tab import ScriptTab

_PAUSE_MILLISECONDS = 150


class ScriptCursorSelection(QObject):
    def __init__(self, script_tab: "ScriptTab") -> None:
        super().__init__(script_tab)
        self._tab = script_tab
        self._is_waiting_for_analysis = False
        self._pause_timer = QTimer(self, singleShot=True, interval=_PAUSE_MILLISECONDS)
        self._pause_timer.timeout.connect(self._choose_at_cursor)
        for text in (script_tab.script_editor, script_tab.script_text_view):
            text.installEventFilter(self)  # the keys
            text.viewport().installEventFilter(self)  # the clicks
        script_tab.episode_changed.connect(self._on_episode_changed)

    def schedule(self) -> None:
        """The user moved the cursor: choose what it is on, soon."""
        self._pause_timer.start()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        is_key = event.type() == QEvent.Type.KeyPress
        is_click = event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton
        if is_key or is_click:
            self.schedule()
        return super().eventFilter(watched, event)

    def _on_episode_changed(self) -> None:
        if self._is_waiting_for_analysis:
            self.schedule()

    def _choose_at_cursor(self) -> None:
        self._is_waiting_for_analysis = self._tab.script_editor.has_pending_change()
        if self._is_waiting_for_analysis:
            return
        tab = self._tab
        text = tab.text_area.pages.currentWidget()
        line_lookup = tab.state.get_line_lookup()
        line_indexes = list_selected_lines(text, line_lookup, has_element_blocks=text is tab.script_editor)
        cues = tab.selection.find_cues_at(line_indexes)
        dialogs = tab.selection.find_dialogs_at(line_indexes)
        if not dialogs and not cues:  # only character lines or indications
            dialogs = self._find_dialogs_of_speeches(line_indexes)
        tab.selection.choose_lines(dialogs, cues)

    def _find_dialogs_of_speeches(self, line_indexes: list[int]) -> tuple[DialogLine, ...]:
        tab, line_lookup = self._tab, self._tab.state.get_line_lookup()
        speeches = {line_index: line_lookup.find_speech_at(line_index) for line_index in line_indexes}
        found = [
            find_dialog_in_speech(tab.selection.dialog_lines, line, speech.first_line_index, speech.last_line_index)
            for line, speech in speeches.items()
            if speech is not None
        ]
        return tuple(dict.fromkeys(dialog_line for dialog_line in found if dialog_line is not None))
