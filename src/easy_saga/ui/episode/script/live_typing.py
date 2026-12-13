"""Livetyping: the script dictated by voice into the editor (the 🎤 Livetyping button of the Script tab's tools row).

Off by default, and off again whenever the button is hidden (another tab, the read view, the original text).
On: the microphone (`microphone_capture.py`) is cut into phrases at the speaker's pauses (`ml/phrase_detection.py`),
each phrase is transcribed in the background by the speech model the rushes use (`ai_models`, one model in memory),
one at a time in the order said, then read as lines (`core/.../editing/dictation_commands.py`: "type Character Joe.
type Dialog Hello guys") and written at the editor's cursor, one undo step per phrase.
"""

from functools import partial

import numpy
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QHideEvent, QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget

from easy_saga.core.episode.script.dialog_spelling import detect_dialog_language
from easy_saga.core.episode.script.editing.dictation_commands import DICTATION_PROMPT, parse_dictation
from easy_saga.core.episode.script.line_types import is_dialog_type
from easy_saga.audio.speech_audio import SPEECH_SAMPLE_RATE
from easy_saga.ml.phrase_detection import PhraseDetector
from easy_saga.ui.common.ai_models import get_shared_speech_transcriber, is_speech_model_downloaded
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.microphone_capture import MicrophoneCapture

LIVE_TYPING_SHORTCUT = "Ctrl+Shift+D"  # Cmd+Shift+D on macOS
_SILENT_MICROPHONE_SAMPLES = 3 * SPEECH_SAMPLE_RATE  # only zeros for 3 s: the microphone is not allowed


class LiveTyping(QWidget):
    """The Livetyping button and its status; writes the dictated phrases in `script_editor`."""

    speech_settings_requested = Signal()  # the status link to Tools ▸ Rush analysis… (to download the model)

    def __init__(self, script_editor: ScriptEditor) -> None:
        super().__init__()
        self._script_editor = script_editor
        self._microphone = MicrophoneCapture(self)
        self._microphone.samples_heard.connect(self._on_samples_heard)
        self._phrase_detector = PhraseDetector()
        self._waiting_phrases: list[numpy.ndarray] = []
        self._is_transcribing = False
        self._session = 0  # a phrase transcribed after Livetyping was switched off (or on again) is dropped
        self._language: str | None = None
        self._heard_count = 0
        self._is_sound_heard = False
        self.toggle_button = QToolButton(checkable=True, autoRaise=True)
        self.toggle_button.toggled.connect(self._on_toggled)
        self.status_label = build_hint_label()
        self.status_label.setTextFormat(Qt.TextFormat.RichText)  # the link to the model
        self.status_label.linkActivated.connect(lambda _link: self.speech_settings_requested.emit())
        row_layout = QHBoxLayout(self)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.addWidget(self.status_label)
        row_layout.addWidget(self.toggle_button)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def is_on(self) -> bool:
        """True while the microphone is listening for dictated phrases."""
        return self._microphone.is_recording()

    def hideEvent(self, event: QHideEvent) -> None:
        self.toggle_button.setChecked(False)  # never listening where the user cannot see it
        super().hideEvent(event)

    def retranslate(self) -> None:
        self.toggle_button.setText(self.tr("🎤 Livetyping"))
        self.toggle_button.setShortcut(QKeySequence(LIVE_TYPING_SHORTCUT))  # after the text: setText resets it
        self.toggle_button.setAccessibleName(self.tr("Livetyping"))
        self.toggle_button.setToolTip(
            self.tr(
                "Dictate the script ({0}): say “type” and a line type, then its words: “type Character Joe. "
                "type Dialog Hello guys”. Words without “type” continue the current line."
            ).format(QKeySequence(LIVE_TYPING_SHORTCUT).toString(QKeySequence.SequenceFormat.NativeText))
        )
        if self.is_on():
            self._show_listening()

    def _on_toggled(self, is_checked: bool) -> None:
        if is_checked:
            self._start()
        else:
            self._stop()

    def _start(self) -> None:
        if not is_speech_model_downloaded():
            self._refuse(self.tr('Speech model not downloaded: <a href="speech">Tools ▸ Rush analysis…</a>'))
            return
        if not self._microphone.start():
            self._refuse(self.tr("No microphone found."))
            return
        self._session += 1
        self._phrase_detector = PhraseDetector()
        self._heard_count = 0
        self._is_sound_heard = False
        self._language = self._read_script_language()
        self._show_listening()

    def _stop(self) -> None:
        self._session += 1
        self._microphone.stop()
        self._waiting_phrases.clear()
        self.status_label.clear()

    def _refuse(self, reason: str) -> None:
        """Switched back off, saying why."""
        self.toggle_button.setChecked(False)
        self.status_label.setText(reason)

    def _read_script_language(self) -> str | None:
        """The language of the script's dialogs; None (the model hears it) when there is no dialog yet."""
        script_elements = self._script_editor.get_elements()
        dialog_texts = [element.text for element in script_elements if is_dialog_type(element.element_type)]
        return detect_dialog_language(dialog_texts) if any(text.strip() for text in dialog_texts) else None

    def _show_listening(self) -> None:
        self.status_label.setText(self.tr("Writing…") if self._is_transcribing else self.tr("Listening…"))

    def _on_samples_heard(self, speech_samples: numpy.ndarray) -> None:
        if not self._check_microphone_allowed(speech_samples):
            return
        self._waiting_phrases.extend(self._phrase_detector.add_samples(speech_samples))
        self._transcribe_next_phrase()

    def _check_microphone_allowed(self, speech_samples: numpy.ndarray) -> bool:
        """False (and off) when the microphone gave only silence for 3 s: on macOS, a microphone not allowed."""
        self._is_sound_heard = self._is_sound_heard or bool(numpy.any(speech_samples))
        self._heard_count += len(speech_samples)
        if self._is_sound_heard or self._heard_count < _SILENT_MICROPHONE_SAMPLES:
            return True
        self._refuse(self.tr("No sound from the microphone: allow it in the system's privacy settings."))
        return False

    def _transcribe_next_phrase(self) -> None:
        if self._is_transcribing or not self._waiting_phrases:
            return
        self._is_transcribing = True
        self._show_listening()
        transcription_task = BackgroundTask(
            get_shared_speech_transcriber().transcribe_phrase,
            self._waiting_phrases.pop(0),
            self._language,
            DICTATION_PROMPT,
        )
        transcription_task.signals.succeeded.connect(partial(self._on_phrase_transcribed, self._session))
        transcription_task.signals.failed.connect(partial(self._on_transcription_failed, self._session))
        transcription_task.start()

    def _on_phrase_transcribed(self, session: int, phrase_text: str) -> None:
        self._is_transcribing = False
        if session == self._session and not self._script_editor.isReadOnly():
            self._script_editor.write_dictated_lines(parse_dictation(phrase_text))
        if self.is_on():
            self._show_listening()
        self._transcribe_next_phrase()  # the phrases said since, maybe in a new session

    def _on_transcription_failed(self, session: int, error_message: str) -> None:
        self._is_transcribing = False
        if session == self._session:
            self._refuse(self.tr("Livetyping stopped: {0}").format(error_message))
        else:
            self._transcribe_next_phrase()
