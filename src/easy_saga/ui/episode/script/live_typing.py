"""Livetyping: the 🎤 Livetyping button of the Script tab's tools row, and the dictation's status beside it.

Off by default, and off again whenever the button is hidden (another tab, the read view, the original text): then
what was not written yet is dropped. Switched off by the user, what was said is still written. The dictation itself
(the microphone, the pieces, the corrections, the editor) is `script_dictation.py`, shared with the dictation of one
line (Cmd+D), whose state the status text also says.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QHideEvent, QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget

from easy_saga.ui.common.dictation_settings import LIVE_TYPING_SHORTCUT
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.episode.script.script_dictation import ScriptDictation


class LiveTyping(QWidget):
    """The Livetyping button and the dictation's status."""

    speech_settings_requested = Signal()  # the status link to Tools ▸ Rush analysis… (to download the model)

    def __init__(self, script_dictation: ScriptDictation) -> None:
        super().__init__()
        self._dictation = script_dictation
        self.toggle_button = QToolButton(checkable=True, autoRaise=True)
        self.toggle_button.toggled.connect(self._on_toggled)
        self.status_label = build_hint_label()
        self.status_label.setTextFormat(Qt.TextFormat.RichText)  # the link to the model
        self.status_label.linkActivated.connect(lambda _link: self.speech_settings_requested.emit())
        script_dictation.status_changed.connect(self.status_label.setText)
        script_dictation.state_changed.connect(self._show_state)
        row_layout = QHBoxLayout(self)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.addWidget(self.status_label)
        row_layout.addWidget(self.toggle_button)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def is_on(self) -> bool:
        """True while Livetyping listens."""
        return self._dictation.is_livetyping()

    def hideEvent(self, event: QHideEvent) -> None:
        self._dictation.cancel()  # never listening where the user cannot see it
        self.status_label.clear()
        super().hideEvent(event)

    def retranslate(self) -> None:
        self.toggle_button.setText(self.tr("🎤 Livetyping"))
        self.toggle_button.setShortcut(QKeySequence(LIVE_TYPING_SHORTCUT))  # after the text: setText resets it
        self.toggle_button.setAccessibleName(self.tr("Livetyping"))
        self.toggle_button.setToolTip(
            self.tr(
                "Dictate the script ({0}): say a line type's cue, then its words: “type Character Joe. type Dialog "
                "Hello guys”, or a character's name and “says”: “Joe says hello”. Words without a cue continue the "
                "current line. The cues are set in Settings ▸ Dictate."
            ).format(QKeySequence(LIVE_TYPING_SHORTCUT).toString(QKeySequence.SequenceFormat.NativeText))
        )

    def _on_toggled(self, is_checked: bool) -> None:
        if is_checked == self._dictation.is_livetyping():
            return
        if not is_checked:
            self._dictation.stop()
        elif not self._dictation.start_livetyping():
            self._show_state()  # refused: the status says why

    def _show_state(self) -> None:
        self.toggle_button.blockSignals(True)
        self.toggle_button.setChecked(self._dictation.is_livetyping())
        self.toggle_button.blockSignals(False)
