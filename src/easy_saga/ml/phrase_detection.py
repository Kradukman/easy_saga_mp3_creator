"""Cut a live microphone stream into spoken phrases at the speaker's pauses, and a long phrase into pieces (dictation).

The samples arrive in small pieces (16 kHz mono float32). Every quarter of a second, the voice detection bundled with
faster-whisper (Silero) looks at the last 1.5 s only, so each check costs about 2 ms whatever the phrase's length: a
phrase starts with the first speech heard and ends after a pause (`dictation.toml` [phrases], 0.5 s), or at 25 s, under
Whisper's 30 s window. Before a phrase, only the last 1.5 s are kept.
While a phrase goes on without a pause, a **piece** is given every `longest_piece_seconds` (Settings ▸ Dictate), so its
words are written while the speaker talks; it is cut at the quietest moment of its last half second, so no word is
cut in two. At the pause, the last piece comes with the whole phrase, to be heard again as one.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy
from faster_whisper.vad import VadOptions, get_speech_timestamps

from easy_saga.audio.speech_audio import SPEECH_SAMPLE_RATE
from easy_saga.core.common.configuration.active import get_configuration

# (start, end) sample indexes of the speech found in some samples.
SpeechFinder = Callable[[numpy.ndarray], list[tuple[int, int]]]

_CHECK_SAMPLES = SPEECH_SAMPLE_RATE // 4
_WINDOW_SAMPLES = SPEECH_SAMPLE_RATE * 3 // 2
_PAD_SAMPLES = SPEECH_SAMPLE_RATE // 5  # kept around the speech: the first and last sounds are not cut
_MAX_PHRASE_SAMPLES = SPEECH_SAMPLE_RATE * 25
_VAD_OPTIONS = VadOptions(min_speech_duration_ms=200, min_silence_duration_ms=300, speech_pad_ms=0)


@dataclass(frozen=True)
class HeardPiece:
    """What the speaker said since the previous piece of the phrase.

    Attributes:
        samples: The piece's samples.
        piece_number: 0 for the first piece of a phrase, then 1, 2…
        phrase_samples: The whole phrase when the speaker paused after this piece, else None (the phrase goes on).
    """

    samples: numpy.ndarray
    piece_number: int
    phrase_samples: numpy.ndarray | None = None

    @property
    def is_phrase_end(self) -> bool:
        """True when the phrase ends with this piece."""
        return self.phrase_samples is not None

    @property
    def is_whole_phrase(self) -> bool:
        """True when this piece is the whole phrase (a short one, said without being cut)."""
        return self.is_phrase_end and self.piece_number == 0


def find_speech_with_silero(speech_samples: numpy.ndarray) -> list[tuple[int, int]]:
    """The speech in these 16 kHz samples, by the Silero voice detection of faster-whisper."""
    speech_timestamps = get_speech_timestamps(speech_samples, _VAD_OPTIONS)
    return [(speech_timestamp["start"], speech_timestamp["end"]) for speech_timestamp in speech_timestamps]


class PhraseDetector:
    """Gives the pieces and phrases of a stream of samples as the speaker talks and pauses.

    `longest_piece_seconds`: a phrase said without a pause is given in pieces of about this length; None: only whole
    phrases.
    """

    def __init__(
        self, find_speech: SpeechFinder = find_speech_with_silero, longest_piece_seconds: float | None = None
    ) -> None:
        phrase_rules = get_configuration().dictation.phrases
        self._find_speech = find_speech
        self._end_silence_samples = round(phrase_rules.end_pause_seconds * SPEECH_SAMPLE_RATE)
        self._quiet_moment_samples = max(1, round(phrase_rules.quiet_moment_seconds * SPEECH_SAMPLE_RATE))
        self._cut_search_samples = round(phrase_rules.cut_search_seconds * SPEECH_SAMPLE_RATE)
        self._longest_piece_samples = (
            round(longest_piece_seconds * SPEECH_SAMPLE_RATE) if longest_piece_seconds else None
        )
        self._samples = numpy.zeros(0, dtype=numpy.float32)
        self._unchecked_count = 0
        self._phrase_start: int | None = None  # where the phrase being said starts in `_samples`
        self._piece_start = 0  # where its next piece starts
        self._piece_number = 0

    def add_samples(self, new_samples: numpy.ndarray) -> list[HeardPiece]:
        """Add the samples just heard; returns the pieces they finished (most often none)."""
        self._samples = numpy.concatenate((self._samples, new_samples.astype(numpy.float32, copy=False)))
        self._unchecked_count += len(new_samples)
        if self._unchecked_count < _CHECK_SAMPLES:
            return []
        self._unchecked_count = 0
        heard_piece = self._check_for_piece()
        return [heard_piece] if heard_piece is not None else []

    def is_in_phrase(self) -> bool:
        """True while the speaker is saying a phrase (it is not finished yet)."""
        return self._phrase_start is not None

    def finish(self) -> HeardPiece | None:
        """The microphone stops: the phrase being said ends now (None when nothing is being said)."""
        if self._phrase_start is None:
            window_start = max(0, len(self._samples) - _WINDOW_SAMPLES)
            speech_ranges = self._find_speech(self._samples[window_start:])
            if not speech_ranges:  # also the last words, not checked yet
                return None
            self._phrase_start = max(0, window_start + speech_ranges[0][0] - _PAD_SAMPLES)
            self._piece_start = self._phrase_start
            self._piece_number = 0
        return self._end_phrase(len(self._samples))

    def _check_for_piece(self) -> HeardPiece | None:
        window_start = max(0, len(self._samples) - _WINDOW_SAMPLES)
        speech_ranges = self._find_speech(self._samples[window_start:])
        if self._phrase_start is None:
            if not speech_ranges:
                self._samples = self._samples[window_start:]  # nothing said: only the last moment is kept
                return None
            self._phrase_start = max(0, window_start + speech_ranges[0][0] - _PAD_SAMPLES)
            self._piece_start = self._phrase_start
            self._piece_number = 0
        speech_end = window_start + speech_ranges[-1][1] if speech_ranges else window_start
        is_pause_long_enough = len(self._samples) - speech_end >= self._end_silence_samples
        is_phrase_too_long = len(self._samples) - self._phrase_start >= _MAX_PHRASE_SAMPLES
        if is_pause_long_enough or is_phrase_too_long:
            phrase_end = (
                len(self._samples) if is_phrase_too_long else min(len(self._samples), speech_end + _PAD_SAMPLES)
            )
            return self._end_phrase(phrase_end)
        if self._longest_piece_samples and len(self._samples) - self._piece_start >= self._longest_piece_samples:
            return self._cut_piece(self._find_quiet_cut())
        return None

    def _cut_piece(self, piece_end: int) -> HeardPiece:
        heard_piece = HeardPiece(self._samples[self._piece_start : piece_end], self._piece_number)
        self._piece_start = piece_end
        self._piece_number += 1
        return heard_piece

    def _end_phrase(self, phrase_end: int) -> HeardPiece:
        phrase_samples = self._samples[self._phrase_start : phrase_end]
        heard_piece = HeardPiece(self._samples[self._piece_start : phrase_end], self._piece_number, phrase_samples)
        self._samples = self._samples[phrase_end:]
        self._phrase_start = None
        return heard_piece

    def _find_quiet_cut(self) -> int:
        """The middle of the quietest moment of the last samples: between two words, not inside one."""
        search_start = max(self._piece_start + 1, len(self._samples) - self._cut_search_samples)
        searched_samples = self._samples[search_start:]
        moment_count = len(searched_samples) // self._quiet_moment_samples
        if moment_count == 0:
            return len(self._samples)
        moments = searched_samples[: moment_count * self._quiet_moment_samples].reshape(moment_count, -1)
        quietest_moment = int(numpy.argmin(numpy.mean(moments * moments, axis=1)))
        return search_start + quietest_moment * self._quiet_moment_samples + self._quiet_moment_samples // 2
