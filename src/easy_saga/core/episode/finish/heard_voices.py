"""The voice of each line heard in the finished episode: a signature per line (the Rushes' voice model, CAM++ by
default), computed once and saved in the project (`transcript_storage.py`: transcripts/<id>-final.voices.npz).

Signatures are unit vectors: the closer two voices, the larger their dot product. They are for the lines they were
computed for: other line times (a new speech to text) or another model, and they are computed again.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy

from easy_saga.audio.srt_file import SubtitleSegment


@dataclass(frozen=True, eq=False)
class HeardVoices:
    """The signature of each heard line (rows of `signatures`, in the lines' order), the lines' times, and the voice
    model that made them."""

    signatures: numpy.ndarray
    starts: tuple[float, ...]
    ends: tuple[float, ...]
    model_key: str

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, HeardVoices):
            return NotImplemented
        return (
            (self.starts, self.ends, self.model_key) == (other.starts, other.ends, other.model_key)
            and self.signatures.shape == other.signatures.shape
            and bool(numpy.allclose(self.signatures, other.signatures))
        )

    def __hash__(self) -> int:
        return hash((self.starts, self.ends, self.model_key))

    def is_for(self, segments: Sequence[SubtitleSegment], model_key: str) -> bool:
        """Made for these lines (same times) with this model."""
        starts = tuple(segment.start_seconds for segment in segments)
        ends = tuple(segment.end_seconds for segment in segments)
        return (self.starts, self.ends, self.model_key) == (starts, ends, model_key)


def build_heard_voices(signatures: numpy.ndarray, segments: Sequence[SubtitleSegment], model_key: str) -> HeardVoices:
    """The voices heard in the finished episode: one signature per subtitle segment, with its times."""
    return HeardVoices(
        numpy.asarray(signatures, dtype=numpy.float32),
        tuple(segment.start_seconds for segment in segments),
        tuple(segment.end_seconds for segment in segments),
        model_key,
    )
