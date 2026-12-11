"""Listen to the finished episode for a sound of the script, with CLAP (the sound library's sound-and-words model).

A sound's words are put in English (`file_name_words.get_text_words`, the glossary of the sound library: "explosion
sourde" → explosion, muffled), then each short window of a silence is scored by how close its audio vector is to the
words' vector. The windows lie on one grid for the whole episode (every `sound_hop_seconds`), so a window is heard once
even when several sounds look for themselves in the same silence.
"""

import math
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import numpy

from easy_saga.audio.speech_audio import read_mono_audio_range
from easy_saga.core.application.sound_library.file_name_words import get_text_words
from easy_saga.core.common.configuration.sections import PlacementRules
from easy_saga.ml.clap_audio_features import CLAP_SAMPLE_RATE


class AudioEmbedder(Protocol):
    """A model turning a sound into a vector comparable with texts (CLAP's audio side)."""

    def embed_audio(self, samples_48k: numpy.ndarray) -> numpy.ndarray:
        """The vector of 48 kHz mono samples."""


class TextEmbedder(Protocol):
    """A model turning texts into vectors comparable with sounds (CLAP's text side)."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector per text."""


AudioReader = Callable[[Path, float, float, int], numpy.ndarray]


class ClapSoundScorer:
    """A `SoundScorer` (`non_spoken_placement`) for one audio file; remembers the windows it has heard."""

    def __init__(
        self,
        audio_path: Path,
        audio_embedder: AudioEmbedder,
        text_embedder: TextEmbedder,
        user_glossary: dict[str, str],
        rules: PlacementRules,
        read_audio: AudioReader = read_mono_audio_range,
    ) -> None:
        self._audio_path = audio_path
        self._audio_embedder = audio_embedder
        self._text_embedder = text_embedder
        self._user_glossary = user_glossary
        self._rules = rules
        self._read_audio = read_audio
        self._window_vectors: dict[int, numpy.ndarray] = {}  # grid index → audio vector

    def score_windows(self, start_seconds: float, end_seconds: float, sound_text: str) -> list[tuple[float, float]]:
        """(window start, likeness) of the grid windows inside [start, end]; none for a sound without words."""
        text_vector = self._embed_sound_text(sound_text)
        if text_vector is None:
            return []
        scores = []
        for grid_index in self._list_grid_indexes(start_seconds, end_seconds):
            window_vector = self._embed_window(grid_index)
            if window_vector is not None:
                scores.append((grid_index * self._rules.sound_hop_seconds, float(window_vector @ text_vector)))
        return scores

    def _embed_sound_text(self, sound_text: str) -> numpy.ndarray | None:
        english_words = get_text_words(sound_text, self._user_glossary)
        if not english_words:
            return None
        return numpy.asarray(self._text_embedder.embed([" ".join(english_words)])[0], dtype=numpy.float32)

    def _list_grid_indexes(self, start_seconds: float, end_seconds: float) -> range:
        """The windows wholly inside [start, end] (at least one, the first, when the silence is shorter)."""
        hop_seconds = self._rules.sound_hop_seconds
        first_index = math.ceil(start_seconds / hop_seconds)
        last_start_seconds = end_seconds - self._rules.sound_window_seconds
        last_index = max(first_index, math.floor(last_start_seconds / hop_seconds))
        return range(first_index, last_index + 1)

    def _embed_window(self, grid_index: int) -> numpy.ndarray | None:
        if grid_index not in self._window_vectors:
            start_seconds = grid_index * self._rules.sound_hop_seconds
            end_seconds = start_seconds + self._rules.sound_window_seconds
            samples = self._read_audio(self._audio_path, start_seconds, end_seconds, CLAP_SAMPLE_RATE)
            self._window_vectors[grid_index] = self._audio_embedder.embed_audio(samples) if len(samples) else None
        return self._window_vectors[grid_index]
