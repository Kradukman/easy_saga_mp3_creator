"""A rush's audio as speech-to-text models want it: 16 kHz, mono, float32 samples.

Decoded with PyAV (installed with faster-whisper) so every rush format is read and resampled the same way.
faster-whisper's own decoder is not used: it passes an argument PyAV 19 removed ("metadata_errors").
"""

from pathlib import Path

import av
import numpy

SPEECH_SAMPLE_RATE = 16000


def read_speech_audio(audio_path: Path) -> numpy.ndarray:
    """The whole file as 16 kHz mono float32 samples (about 230 MB for an hour).

    Raises:
        av.FFmpegError: The file is not a readable audio file.
    """
    resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=SPEECH_SAMPLE_RATE)
    sample_parts: list[numpy.ndarray] = []
    with av.open(str(audio_path)) as container:
        for decoded_frame in container.decode(audio=0):
            sample_parts.extend(_to_samples(resampler.resample(decoded_frame)))
        sample_parts.extend(_to_samples(resampler.resample(None)))  # what the resampler still holds
    if not sample_parts:
        return numpy.zeros(0, dtype=numpy.float32)
    return numpy.concatenate(sample_parts)


def _to_samples(resampled_frames: list[av.AudioFrame]) -> list[numpy.ndarray]:
    # Packed mono float frames: shape (1, samples).
    return [resampled_frame.to_ndarray().reshape(-1) for resampled_frame in resampled_frames]
