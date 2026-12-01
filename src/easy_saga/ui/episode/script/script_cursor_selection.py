"""The cursor in the script's text chooses the episode's character and dialog (`EpisodeSelection`).

On what the user does only (a click, a key, a line shown from a list): a script loaded or written again moves the cursor
without choosing. A moment after the last one, so holding an arrow key stays instant. While typing, the lines known are
those of before: the dialog is chosen once the script is analyzed again. The text never follows the selection.
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, Qt, QTimer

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
        line_index = self._tab.views.get_current_script_line()
        speech = self._tab.state.get_line_lookup().find_speech_at(line_index)
        if speech is not None:
            self._tab.selection.choose_dialog_of_speech(line_index, speech.first_line_index, speech.last_line_index)
