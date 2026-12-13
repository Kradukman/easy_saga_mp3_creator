"""A rush's audio as speech-to-text models want it: 16 kHz, mono, float32 samples (or any other rate a model wants:
the sound library's models read 16 and 48 kHz).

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
    return read_mono_audio(audio_path, SPEECH_SAMPLE_RATE)


def read_mono_audio(audio_path: Path, sample_rate: int) -> numpy.ndarray:
    """The whole file as mono float32 samples at `sample_rate` (same errors as `read_speech_audio`)."""
    resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=sample_rate)
    sample_parts: list[numpy.ndarray] = []
    with av.open(str(audio_path)) as container:
        for decoded_frame in container.decode(audio=0):
            sample_parts.extend(_to_samples(resampler.resample(decoded_frame)))
        sample_parts.extend(_to_samples(resampler.resample(None)))  # what the resampler still holds
    if not sample_parts:
        return numpy.zeros(0, dtype=numpy.float32)
    return numpy.concatenate(sample_parts)


def read_mono_audio_range(
    audio_path: Path, start_seconds: float, end_seconds: float, sample_rate: int
) -> numpy.ndarray:
    """The samples of [start, end] only, mono float32 at `sample_rate`: a few seconds of a long episode without
    decoding it all (same errors as `read_speech_audio`). Seeks to the key frame before `start`, then decodes."""
    resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=sample_rate)
    sample_parts: list[numpy.ndarray] = []
    first_sample_seconds: float | None = None
    with av.open(str(audio_path)) as container:
        container.seek(int(max(0.0, start_seconds) * av.time_base), any_frame=False)
        for decoded_frame in container.decode(audio=0):
            if first_sample_seconds is None:
                first_sample_seconds = float(decoded_frame.time or 0.0)
            sample_parts.extend(_to_samples(resampler.resample(decoded_frame)))
            if decoded_frame.time is not None and decoded_frame.time > end_seconds:
                break
    if not sample_parts or first_sample_seconds is None:
        return numpy.zeros(0, dtype=numpy.float32)
    samples = numpy.concatenate(sample_parts)
    first_index = max(0, round((start_seconds - first_sample_seconds) * sample_rate))
    return samples[first_index : first_index + round((end_seconds - start_seconds) * sample_rate)]


class SpeechResampler:
    """Live audio (a microphone's interleaved float32 samples, any rate and channels) as 16 kHz mono, piece by piece.

    The same PyAV resampler as the files, kept between the pieces so their joins make no click.
    """

    def __init__(self, sample_rate: int, channel_count: int) -> None:
        self._sample_rate = sample_rate
        self._layout = "mono" if channel_count == 1 else "stereo" if channel_count == 2 else f"{channel_count}c"
        self._channel_count = channel_count
        self._resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=SPEECH_SAMPLE_RATE)

    def resample(self, interleaved_samples: numpy.ndarray) -> numpy.ndarray:
        """These samples (channels interleaved) at 16 kHz mono; a few may come with the next piece."""
        usable_count = len(interleaved_samples) - len(interleaved_samples) % self._channel_count
        if not usable_count:
            return numpy.zeros(0, dtype=numpy.float32)
        packed_samples = interleaved_samples[:usable_count].astype(numpy.float32).reshape(1, -1)
        audio_frame = av.AudioFrame.from_ndarray(packed_samples, format="flt", layout=self._layout)
        audio_frame.sample_rate = self._sample_rate
        resampled_parts = _to_samples(self._resampler.resample(audio_frame))
        return numpy.concatenate(resampled_parts) if resampled_parts else numpy.zeros(0, dtype=numpy.float32)


def _to_samples(resampled_frames: list[av.AudioFrame]) -> list[numpy.ndarray]:
    # Packed mono float frames: shape (1, samples).
    return [resampled_frame.to_ndarray().reshape(-1) for resampled_frame in resampled_frames]
