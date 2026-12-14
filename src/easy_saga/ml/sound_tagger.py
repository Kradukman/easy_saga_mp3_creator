"""What a sound is, in AudioSet's 527 labels ("Thump, thud", "Stream", "Crowd"…): CED run by sherpa-onnx on the CPU.

The model hears 16 kHz mono samples and gives a probability per label (several labels can be true at once).
It was trained on 10 s clips and fails on sounds much longer (its time positions end near 30 s) or shorter than
0.2 s: a long sound is heard in 10 s chunks (a label's probability is its best over the chunks), a short one is padded
with silence. The model is loaded on its first use, not when the app starts.
"""

import csv
import threading
from pathlib import Path

import numpy
import sherpa_onnx

from easy_saga.audio.speech_audio import SPEECH_SAMPLE_RATE
from easy_saga.ml.model_files import CED_LABELS_FILE_NAME, CED_MODEL_FILE_NAME, CED_SOUND_MODEL

TAGGER_SAMPLE_RATE = SPEECH_SAMPLE_RATE  # 16 kHz
_SHORTEST_SOUND_SAMPLES = TAGGER_SAMPLE_RATE // 2  # shorter sounds are padded with silence
CHUNK_SAMPLES = 10 * TAGGER_SAMPLE_RATE  # what the model was trained on
_LARGEST_CHUNK_COUNT = 30  # a 5 min sound is heard whole; a longer one, at 30 chunks spread over it


class SoundTagger:
    """The CED model of `model_folder`, loaded once (thread-safe for loading; one sound at a time)."""

    model_name = CED_SOUND_MODEL.name  # the cache's key

    def __init__(self, model_folder: Path, cpu_thread_count: int = 1) -> None:
        self._model_folder = model_folder
        self._cpu_thread_count = max(1, cpu_thread_count)
        self._loading_lock = threading.Lock()
        self._tagger: sherpa_onnx.AudioTagging | None = None
        self._labels: list[str] | None = None

    def get_labels(self) -> list[str]:
        """The 527 AudioSet labels, in the model's order."""
        if self._labels is None:
            with (self._model_folder / CED_LABELS_FILE_NAME).open(encoding="utf-8", newline="") as labels_file:
                self._labels = [label_row["display_name"] for label_row in csv.DictReader(labels_file)]
        return self._labels

    def score(self, samples: numpy.ndarray) -> dict[str, float]:
        """The probability of every label for 16 kHz mono samples (its best over the 10 s chunks)."""
        label_scores: dict[str, float] = {}
        for chunk_samples in _cut_chunks(samples):
            for label, probability in self._score_chunk(chunk_samples).items():
                label_scores[label] = max(probability, label_scores.get(label, 0.0))
        return label_scores

    def _score_chunk(self, chunk_samples: numpy.ndarray) -> dict[str, float]:
        tagger = self._load_model_once()
        if len(chunk_samples) < _SHORTEST_SOUND_SAMPLES:
            chunk_samples = numpy.pad(chunk_samples, (0, _SHORTEST_SOUND_SAMPLES - len(chunk_samples)))
        stream = tagger.create_stream()
        stream.accept_waveform(TAGGER_SAMPLE_RATE, chunk_samples)
        audio_events = tagger.compute(stream, len(self.get_labels()))
        return {audio_event.name: float(audio_event.prob) for audio_event in audio_events}

    def _load_model_once(self) -> sherpa_onnx.AudioTagging:
        with self._loading_lock:
            if self._tagger is None:
                model_config = sherpa_onnx.AudioTaggingModelConfig(
                    ced=str(self._model_folder / CED_MODEL_FILE_NAME), num_threads=self._cpu_thread_count
                )
                self._tagger = sherpa_onnx.AudioTagging(
                    sherpa_onnx.AudioTaggingConfig(
                        model=model_config, labels=str(self._model_folder / CED_LABELS_FILE_NAME)
                    )
                )
            return self._tagger


def _cut_chunks(samples: numpy.ndarray) -> list[numpy.ndarray]:
    """10 s chunks of the sound (the last one shorter), at most `_LARGEST_CHUNK_COUNT` spread over a long sound."""
    chunk_starts = list(range(0, max(1, len(samples)), CHUNK_SAMPLES))
    if len(chunk_starts) > _LARGEST_CHUNK_COUNT:
        chunk_starts = [
            chunk_starts[round(index)] for index in numpy.linspace(0, len(chunk_starts) - 1, _LARGEST_CHUNK_COUNT)
        ]
    chunks = [samples[chunk_start : chunk_start + CHUNK_SAMPLES] for chunk_start in chunk_starts]
    if len(chunks) > 1 and len(chunks[-1]) < _SHORTEST_SOUND_SAMPLES:
        chunks.pop()  # a few samples left at the end: already heard with the chunk before
    return chunks
