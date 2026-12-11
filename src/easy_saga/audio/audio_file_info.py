"""What is known about an audio file before reading its samples: rate, length, channels."""

from dataclasses import dataclass
from pathlib import Path

import soundfile


@dataclass(frozen=True)
class AudioFileInfo:
    """The header of an audio file.

    Attributes:
        file_path: Where the file is.
        sample_rate: Samples per second and per channel (e.g. 48000).
        frame_count: Samples per channel in the whole file.
        channel_count: 1 for mono, 2 for stereo…
    """

    file_path: Path
    sample_rate: int
    frame_count: int
    channel_count: int

    @property
    def duration_seconds(self) -> float:
        """The file's length in seconds (0 when the header gives no sample rate)."""
        return self.frame_count / self.sample_rate if self.sample_rate else 0.0


def read_audio_file_info(file_path: Path) -> AudioFileInfo:
    """Read the header of `file_path`.

    Raises:
        soundfile.LibsndfileError: The file is not a readable audio file.
    """
    header = soundfile.info(str(file_path))
    return AudioFileInfo(
        file_path=file_path,
        sample_rate=int(header.samplerate),
        frame_count=int(header.frames),
        channel_count=int(header.channels),
    )
