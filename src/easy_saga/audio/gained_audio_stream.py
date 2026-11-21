"""A rush read for playing, its volume changes applied: float samples, block by block, the file only read.

The gain is a function of time (the rush's passages, from `core/episode/rushes/rush_gain.py`), applied to each
sample of each block, then clipped to full scale like a mixer would. It can change while playing: the next block
uses it, so a drag on the waveform is heard at once.
"""

from collections.abc import Callable
from pathlib import Path

import numpy
import soundfile

GainFactors = Callable[[numpy.ndarray], numpy.ndarray]  # times (seconds) -> linear factors


def no_gain(times_seconds: numpy.ndarray) -> numpy.ndarray:
    return numpy.ones(len(times_seconds), dtype=numpy.float32)


class GainedAudioReader:
    """Reads an audio file as interleaved float32 frames (mono, or stereo for files of 2 channels or more)."""

    def __init__(self, audio_path: Path, gain_factors: GainFactors = no_gain) -> None:
        self._sound_file = soundfile.SoundFile(str(audio_path))  # read only: the file is never written
        self.sample_rate = self._sound_file.samplerate
        self.frame_count = self._sound_file.frames
        self.channel_count = 1 if self._sound_file.channels == 1 else 2
        self._gain_factors = gain_factors
        self._next_frame = 0

    @property
    def position_seconds(self) -> float:
        return self._next_frame / self.sample_rate

    @property
    def bytes_per_frame(self) -> int:
        return self.channel_count * 4  # float32

    def set_gain(self, gain_factors: GainFactors) -> None:
        """The new gain is used from the next block read."""
        self._gain_factors = gain_factors

    def seek(self, seconds: float) -> None:
        self._next_frame = min(max(round(seconds * self.sample_rate), 0), self.frame_count)
        self._sound_file.seek(self._next_frame)

    def read(self, frame_count: int) -> bytes:
        """The next `frame_count` frames (fewer at the end of the file, b"" after it), gain applied."""
        block = self._sound_file.read(max(frame_count, 0), dtype="float32", always_2d=True)
        if not len(block):
            return b""
        if block.shape[1] > 2:  # surround: played as stereo (first two channels)
            block = block[:, :2]
        times_seconds = (self._next_frame + numpy.arange(len(block))) / self.sample_rate
        self._next_frame += len(block)
        gained_block = block * self._gain_factors(times_seconds)[:, None]
        return numpy.clip(gained_block, -1.0, 1.0).astype(numpy.float32).tobytes()

    def close(self) -> None:
        self._sound_file.close()
