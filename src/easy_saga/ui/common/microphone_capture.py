"""The computer's default microphone, heard as 16 kHz mono samples for speech to text (dictation).

Qt's `QAudioSource` records in the device's own format (its preferred rate and channels, float when it can); the
samples are made 16 kHz mono by `audio/speech_audio.SpeechResampler`. On macOS, a microphone the user did not allow
gives silence, not an error: the owner sees it in the samples (`phrase_listener.py`).
"""

import numpy
from PySide6.QtCore import QIODevice, QObject, Signal
from PySide6.QtMultimedia import QAudioDevice, QAudioFormat, QAudioSource, QMediaDevices

from easy_saga.audio.speech_audio import SpeechResampler

# Each sample format as numpy reads it, and the number that makes it -1..1.
_NUMPY_TYPES = {
    QAudioFormat.SampleFormat.Float: (numpy.float32, 1.0),
    QAudioFormat.SampleFormat.Int16: (numpy.int16, 32768.0),
    QAudioFormat.SampleFormat.Int32: (numpy.int32, 2147483648.0),
    QAudioFormat.SampleFormat.UInt8: (numpy.uint8, 128.0),
}


class MicrophoneCapture(QObject):
    """Records the default microphone while started; `samples_heard` gives 16 kHz mono float32 samples."""

    samples_heard = Signal(object)  # numpy.ndarray

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._audio_source: QAudioSource | None = None
        self._recorded_device: QIODevice | None = None
        self._resampler: SpeechResampler | None = None
        self._audio_format = QAudioFormat()

    def start(self) -> bool:
        """Start recording; False when the computer has no microphone or its format is unknown."""
        input_device = QMediaDevices.defaultAudioInput()
        if input_device.isNull():
            return False
        self._audio_format = _choose_format(input_device.preferredFormat(), input_device)
        if self._audio_format.sampleFormat() not in _NUMPY_TYPES:
            return False
        self._resampler = SpeechResampler(self._audio_format.sampleRate(), self._audio_format.channelCount())
        self._audio_source = QAudioSource(input_device, self._audio_format, self)
        self._recorded_device = self._audio_source.start()
        self._recorded_device.readyRead.connect(self._on_ready_read)
        return True

    def stop(self) -> None:
        """Stop recording (nothing more is heard)."""
        if self._audio_source is not None:
            self._audio_source.stop()
            self._audio_source.deleteLater()
        self._audio_source = None
        self._recorded_device = None

    def is_recording(self) -> bool:
        """True between `start` and `stop`."""
        return self._audio_source is not None

    def _on_ready_read(self) -> None:
        if self._recorded_device is None or self._resampler is None:
            return
        recorded_bytes = bytes(self._recorded_device.readAll().data())
        numpy_type, full_scale = _NUMPY_TYPES[self._audio_format.sampleFormat()]
        whole_bytes = len(recorded_bytes) - len(recorded_bytes) % numpy.dtype(numpy_type).itemsize
        raw_samples = numpy.frombuffer(recorded_bytes[:whole_bytes], dtype=numpy_type).astype(numpy.float32)
        if numpy_type is numpy.uint8:
            raw_samples -= full_scale  # unsigned: silence is in the middle
        speech_samples = self._resampler.resample(raw_samples / full_scale)
        if len(speech_samples):
            self.samples_heard.emit(speech_samples)


def _choose_format(preferred_format: QAudioFormat, input_device: QAudioDevice) -> QAudioFormat:
    """The device's own rate and channels, in float when it can (no conversion loss)."""
    float_format = QAudioFormat(preferred_format)
    float_format.setSampleFormat(QAudioFormat.SampleFormat.Float)
    return float_format if input_device.isFormatSupported(float_format) else preferred_format
