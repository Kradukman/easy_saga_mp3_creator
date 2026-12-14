"""A rush read for playing, its volume changes applied: float samples, block by block, the file only read.

The gain is a function of time (the rush's passages, from `core/episode/rushes/rush_gain.py`), applied to each
sample of each block, then clipped to full scale like a mixer would. It can change while playing: the next block
uses it, so a drag on the waveform is heard at once.

The frames are given at the file's rate and channels (mono, or stereo), unless the sound device wants others
(`set_output_format`: Windows and some Linux devices take only their own rate): each block is then resampled by
linear interpolation from where the last one ended, and mixed to the device's channels.
"""

from collections.abc import Callable
from pathlib import Path

import numpy
import soundfile

GainFactors = Callable[[numpy.ndarray], numpy.ndarray]  # times (seconds) -> linear factors


def no_gain(times_seconds: numpy.ndarray) -> numpy.ndarray:
    """The gain of a rush whose volume was never changed: 1.0 at every time."""
    return numpy.ones(len(times_seconds), dtype=numpy.float32)


class GainedAudioReader:
    """Reads an audio file as interleaved float32 frames (mono, or stereo for files of 2 channels or more)."""

    def __init__(self, audio_path: Path, gain_factors: GainFactors = no_gain) -> None:
        self._sound_file = soundfile.SoundFile(str(audio_path))  # read only: the file is never written
        self.sample_rate = self._sound_file.samplerate
        self.frame_count = self._sound_file.frames
        self.file_channel_count = 1 if self._sound_file.channels == 1 else 2  # surround is played as stereo
        self.channel_count = self.file_channel_count  # of the frames `read` gives
        self.output_sample_rate = self.sample_rate  # of the frames `read` gives
        self._gain_factors = gain_factors
        self._next_frame = 0
        self._source_position = 0.0  # the file frame the next output frame starts at (resampled: between two frames)

    @property
    def position_seconds(self) -> float:
        """Where the next read starts, in seconds from the file's start."""
        return self._next_frame / self.sample_rate

    @property
    def bytes_per_frame(self) -> int:
        """The size of one frame of what `read` gives: one float32 per channel."""
        return self.channel_count * 4  # float32

    def set_output_format(self, sample_rate: int, channel_count: int) -> None:
        """Give the frames at the device's rate and channel count (1 or 2) from now on."""
        self.output_sample_rate = sample_rate
        self.channel_count = channel_count

    def count_remaining_frames(self) -> int:
        """The frames `read` still has to give, at the output rate (resampled: up to the file's last frame)."""
        step = self.sample_rate / self.output_sample_rate  # file frames per output frame
        last_position = self.frame_count - 1
        if self._source_position > last_position:
            return 0
        return int((last_position - self._source_position) / step) + 1

    def set_gain(self, gain_factors: GainFactors) -> None:
        """The new gain is used from the next block read."""
        self._gain_factors = gain_factors

    def seek(self, seconds: float) -> None:
        """Go to `seconds` (kept inside the file): the next read starts there."""
        self._next_frame = min(max(round(seconds * self.sample_rate), 0), self.frame_count)
        self._source_position = float(self._next_frame)
        self._sound_file.seek(self._next_frame)

    def read(self, frame_count: int) -> bytes:
        """The next `frame_count` frames at the output rate (fewer at the end of the file, b"" after it), gain
        applied."""
        if self.output_sample_rate == self.sample_rate:
            block, times_seconds = self._read_file_block(frame_count)
        else:
            block, times_seconds = self._read_resampled_block(frame_count)
        if not len(block):
            return b""
        gained_block = self._mix_to_output_channels(block) * self._gain_factors(times_seconds)[:, None]
        return numpy.clip(gained_block, -1.0, 1.0).astype(numpy.float32).tobytes()

    def _read_file_block(self, frame_count: int) -> tuple[numpy.ndarray, numpy.ndarray]:
        """The file's next frames as they are, and their times."""
        block = self._read_frames(frame_count)
        times_seconds = (self._next_frame + numpy.arange(len(block))) / self.sample_rate
        self._next_frame += len(block)
        self._source_position = float(self._next_frame)
        return block, times_seconds

    def _read_resampled_block(self, frame_count: int) -> tuple[numpy.ndarray, numpy.ndarray]:
        """`frame_count` frames at the output rate, each interpolated between the two file frames around its time."""
        step = self.sample_rate / self.output_sample_rate  # file frames per output frame
        positions = self._source_position + numpy.arange(max(frame_count, 0)) * step
        positions = positions[positions <= self.frame_count - 1]
        if not len(positions):
            return numpy.empty((0, self.file_channel_count), dtype=numpy.float32), numpy.empty(0)
        first_frame = int(positions[0])
        self._sound_file.seek(first_frame)
        file_block = self._read_frames(int(positions[-1]) + 2 - first_frame)  # the frame after the last one too
        file_indexes = numpy.arange(len(file_block))
        interpolated_channels = [
            numpy.interp(positions - first_frame, file_indexes, file_block[:, channel])
            for channel in range(file_block.shape[1])
        ]
        block = numpy.column_stack(interpolated_channels)
        self._source_position = float(positions[-1] + step)
        self._next_frame = min(int(self._source_position), self.frame_count)
        return block, positions / self.sample_rate

    def _read_frames(self, frame_count: int) -> numpy.ndarray:
        """The file's next frames from where it stands, as float32, 1 or 2 channels (surround: its first two)."""
        block = self._sound_file.read(max(frame_count, 0), dtype="float32", always_2d=True)
        return block[:, :2] if block.shape[1] > 2 else block

    def _mix_to_output_channels(self, block: numpy.ndarray) -> numpy.ndarray:
        """Mono doubled for a stereo device, stereo averaged for a mono one."""
        if block.shape[1] == self.channel_count:
            return block
        if self.channel_count == 2:
            return numpy.repeat(block, 2, axis=1)
        return block.mean(axis=1, keepdims=True)

    def close(self) -> None:
        """Close the file; the reader is not used after."""
        self._sound_file.close()
