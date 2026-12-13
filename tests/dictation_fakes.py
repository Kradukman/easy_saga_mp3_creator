"""Fakes of the dictation's microphone, phrase cutting and speech model (no sound card, no model is used).

`install_fake_speech` puts them in place of the real ones; `say` makes the fake microphone hear a sound the fake
detector reads as a piece, the last piece of a phrase, or a whole short phrase. The fake model says "w<tenths of a
second>".
"""

import numpy
from PySide6.QtCore import QObject, Signal

from easy_saga.ml.phrase_detection import HeardPiece
from easy_saga.ui.common import phrase_listener as phrase_listener_module
from easy_saga.ui.common.phrase_listener import PhraseListener


class FakeMicrophone(QObject):
    samples_heard = Signal(object)
    is_present = True

    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_recording = False

    def start(self):
        self._is_recording = FakeMicrophone.is_present
        return self._is_recording

    def stop(self):
        self._is_recording = False

    def is_recording(self):
        return self._is_recording


PIECE, LAST_PIECE, WHOLE_PHRASE = 1.0, 2.0, 3.0  # what the fake detector makes of a sound starting with this value


class FakeDetector:
    """A sound starting with PIECE is a piece of a phrase; LAST_PIECE ends a cut phrase; WHOLE_PHRASE is a short one."""

    def __init__(self, longest_piece_seconds=None):
        self.piece_number = 0
        self.phrase_samples = []

    def add_samples(self, new_samples):
        kind = float(new_samples[0])
        if kind == WHOLE_PHRASE:
            return [HeardPiece(new_samples, 0, new_samples)]
        self.phrase_samples.append(new_samples)
        heard_piece = HeardPiece(new_samples, self.piece_number)
        if kind == LAST_PIECE:
            heard_piece = HeardPiece(new_samples, self.piece_number, numpy.concatenate(self.phrase_samples))
            self.piece_number, self.phrase_samples = 0, []
            return [heard_piece]
        self.piece_number += 1
        return [heard_piece]

    def finish(self):
        if not self.phrase_samples:
            return None
        return HeardPiece(self.phrase_samples[-1], self.piece_number, numpy.concatenate(self.phrase_samples))


class FakeTranscriber:
    """Says the texts of `heard_texts` in order; when there are none, "w<length in tenths of a second>" (a piece and
    its whole phrase are then told apart)."""

    def __init__(self):
        self.calls = []
        self.heard_texts = []

    def transcribe_phrase(self, speech_samples, language, prompt):
        self.calls.append((len(speech_samples), language, prompt))
        if self.heard_texts:
            return self.heard_texts.pop(0)
        return f"w{len(speech_samples) // 1600}"


def install_fake_speech(monkeypatch) -> "FakeTranscriber":
    """The fake microphone, detector and speech model, for the listener and every dictation built on it."""
    transcriber = FakeTranscriber()
    FakeMicrophone.is_present = True
    monkeypatch.setattr(phrase_listener_module, "MicrophoneCapture", FakeMicrophone)
    monkeypatch.setattr(phrase_listener_module, "PhraseDetector", FakeDetector)
    monkeypatch.setattr(phrase_listener_module, "is_speech_model_downloaded", lambda: True)
    monkeypatch.setattr(phrase_listener_module, "get_shared_speech_transcriber", lambda: transcriber)
    return transcriber


def say(phrase_listener: PhraseListener, kind: float, tenths: int = 1) -> None:
    """The microphone hears a sound the fake detector reads as `kind`, `tenths` tenths of a second long."""
    phrase_listener._microphone.samples_heard.emit(numpy.full(1600 * tenths, kind, dtype=numpy.float32))
