"""Cut a live microphone stream into spoken phrases, at the speaker's pauses (Livetyping).

The samples arrive in small pieces (16 kHz mono float32). Every quarter of a second, the voice detection bundled with
faster-whisper (Silero) looks at the last 1.5 s only, so each check costs about 2 ms whatever the phrase's length: a
phrase starts with the first speech heard and ends after 0.8 s without speech (or at 25 s, under Whisper's 30 s window).
Before a phrase, only the last 1.5 s are kept.
"""

from collections.abc import Callable

import numpy
from faster_whisper.vad import VadOptions, get_speech_timestamps

from easy_saga.audio.speech_audio import SPEECH_SAMPLE_RATE

# (start, end) sample indexes of the speech found in some samples.
SpeechFinder = Callable[[numpy.ndarray], list[tuple[int, int]]]

_CHECK_SAMPLES = SPEECH_SAMPLE_RATE // 4
_WINDOW_SAMPLES = SPEECH_SAMPLE_RATE * 3 // 2
_END_SILENCE_SAMPLES = SPEECH_SAMPLE_RATE * 8 // 10
_PAD_SAMPLES = SPEECH_SAMPLE_RATE // 5  # kept around the speech: the first and last sounds are not cut
_MAX_PHRASE_SAMPLES = SPEECH_SAMPLE_RATE * 25
_VAD_OPTIONS = VadOptions(min_speech_duration_ms=200, min_silence_duration_ms=300, speech_pad_ms=0)


def find_speech_with_silero(speech_samples: numpy.ndarray) -> list[tuple[int, int]]:
    """The speech in these 16 kHz samples, by the Silero voice detection of faster-whisper."""
    speech_timestamps = get_speech_timestamps(speech_samples, _VAD_OPTIONS)
    return [(speech_timestamp["start"], speech_timestamp["end"]) for speech_timestamp in speech_timestamps]


class PhraseDetector:
    """Gives the phrases of a stream of samples as soon as the speaker pauses after each."""

    def __init__(self, find_speech: SpeechFinder = find_speech_with_silero) -> None:
        self._find_speech = find_speech
        self._samples = numpy.zeros(0, dtype=numpy.float32)
        self._unchecked_count = 0
        self._phrase_start: int | None = None  # where the phrase being said starts in `_samples`

    def add_samples(self, new_samples: numpy.ndarray) -> list[numpy.ndarray]:
        """Add the samples just heard; returns the phrases they ended (most often none)."""
        self._samples = numpy.concatenate((self._samples, new_samples.astype(numpy.float32, copy=False)))
        self._unchecked_count += len(new_samples)
        if self._unchecked_count < _CHECK_SAMPLES:
            return []
        self._unchecked_count = 0
        finished_phrase = self._check_for_phrase()
        return [finished_phrase] if finished_phrase is not None else []

    def is_in_phrase(self) -> bool:
        """True while the speaker is saying a phrase (it is not finished yet)."""
        return self._phrase_start is not None

    def _check_for_phrase(self) -> numpy.ndarray | None:
        window_start = max(0, len(self._samples) - _WINDOW_SAMPLES)
        speech_ranges = self._find_speech(self._samples[window_start:])
        if self._phrase_start is None:
            if not speech_ranges:
                self._samples = self._samples[window_start:]  # nothing said: only the last moment is kept
                return None
            self._phrase_start = max(0, window_start + speech_ranges[0][0] - _PAD_SAMPLES)
        speech_end = window_start + speech_ranges[-1][1] if speech_ranges else window_start
        is_pause_long_enough = len(self._samples) - speech_end >= _END_SILENCE_SAMPLES
        is_phrase_too_long = len(self._samples) - self._phrase_start >= _MAX_PHRASE_SAMPLES
        if not is_pause_long_enough and not is_phrase_too_long:
            return None
        phrase_end = len(self._samples) if is_phrase_too_long else min(len(self._samples), speech_end + _PAD_SAMPLES)
        finished_phrase = self._samples[self._phrase_start : phrase_end]
        self._samples = self._samples[phrase_end:]
        self._phrase_start = None
        return finished_phrase
