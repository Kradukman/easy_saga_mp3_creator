"""What CLAP's audio model reads: a 10 s log-mel spectrogram of 48 kHz mono samples.

A numpy port of Hugging Face's `ClapFeatureExtractor` as `laion/clap-htsat-unfused` uses it (no fusion): power
spectrogram (Hann window of 1024 samples, hop of 480, centred with reflected edges), 64 Slaney mel bands from 50 to
14 000 Hz, in dB. A sound shorter than 10 s is repeated, then padded with silence; a longer one is cut into 10 s
windows (Hugging Face picks one at random; here up to `LARGEST_WINDOW_COUNT`, spread over the sound, are averaged
by the caller).
"""

import numpy

CLAP_SAMPLE_RATE = 48000
WINDOW_SAMPLES = 10 * CLAP_SAMPLE_RATE  # 10 s: what the model hears at once
LARGEST_WINDOW_COUNT = 3  # a long sound is heard at its start, middle and end
_FFT_SIZE = 1024
_HOP_SAMPLES = 480
_MEL_BAND_COUNT = 64
_LOWEST_FREQUENCY, _HIGHEST_FREQUENCY = 50.0, 14000.0
_SMALLEST_POWER = 1e-10  # floor of the power before the log (silence)


def build_clap_inputs(samples: numpy.ndarray) -> numpy.ndarray:
    """The model's input for 48 kHz mono samples: shape (windows, 1, 1001, 64), float32."""
    windows = [_repeat_to_window(samples)] if len(samples) <= WINDOW_SAMPLES else _cut_windows(samples)
    mel_filters = _build_slaney_mel_filters()
    return numpy.stack([_compute_log_mel(window, mel_filters)[None, :, :] for window in windows]).astype(numpy.float32)


def _repeat_to_window(samples: numpy.ndarray) -> numpy.ndarray:
    """A short sound repeated as many whole times as fit in 10 s, then padded with silence ("repeatpad")."""
    if len(samples) == 0:
        return numpy.zeros(WINDOW_SAMPLES, dtype=numpy.float32)
    repeated_samples = numpy.tile(samples, WINDOW_SAMPLES // len(samples))
    return numpy.pad(repeated_samples, (0, WINDOW_SAMPLES - len(repeated_samples)))


def _cut_windows(samples: numpy.ndarray) -> list[numpy.ndarray]:
    """Up to `LARGEST_WINDOW_COUNT` 10 s windows, from the start to the end of a long sound."""
    window_count = min(LARGEST_WINDOW_COUNT, -(-len(samples) // WINDOW_SAMPLES))
    window_starts = numpy.linspace(0, len(samples) - WINDOW_SAMPLES, window_count).astype(int)
    return [samples[window_start : window_start + WINDOW_SAMPLES] for window_start in window_starts]


def _compute_log_mel(window: numpy.ndarray, mel_filters: numpy.ndarray) -> numpy.ndarray:
    """(frames, 64) log-mel power of one 10 s window: 1001 frames."""
    padded_samples = numpy.pad(window, _FFT_SIZE // 2, mode="reflect")
    frame_count = 1 + (len(padded_samples) - _FFT_SIZE) // _HOP_SAMPLES
    frames = numpy.lib.stride_tricks.sliding_window_view(padded_samples, _FFT_SIZE)[::_HOP_SAMPLES][:frame_count]
    hann_window = 0.5 - 0.5 * numpy.cos(2 * numpy.pi * numpy.arange(_FFT_SIZE) / _FFT_SIZE)  # periodic
    power_spectrum = numpy.abs(numpy.fft.rfft(frames * hann_window, axis=1)) ** 2
    mel_power = power_spectrum @ mel_filters
    return 10.0 * numpy.log10(numpy.maximum(mel_power, _SMALLEST_POWER))


def _build_slaney_mel_filters() -> numpy.ndarray:
    """(513 frequency bins, 64 bands) triangular filters on the Slaney mel scale, area-normalised (as librosa)."""
    fft_frequencies = numpy.linspace(0, CLAP_SAMPLE_RATE // 2, _FFT_SIZE // 2 + 1)
    band_edges_mel = numpy.linspace(
        _hertz_to_mel(_LOWEST_FREQUENCY), _hertz_to_mel(_HIGHEST_FREQUENCY), _MEL_BAND_COUNT + 2
    )
    band_edges = _mel_to_hertz(band_edges_mel)
    edge_gaps = numpy.diff(band_edges)
    slopes = band_edges[None, :] - fft_frequencies[:, None]
    falling_side = -slopes[:, :-2] / edge_gaps[:-1]
    rising_side = slopes[:, 2:] / edge_gaps[1:]
    mel_filters = numpy.maximum(0.0, numpy.minimum(falling_side, rising_side))
    return mel_filters * (2.0 / (band_edges[2:] - band_edges[:-2]))[None, :]


# The Slaney mel scale: linear below 1 kHz, logarithmic above.
_LINEAR_MEL_PER_HERTZ = 3.0 / 200.0
_LOG_START_HERTZ, _LOG_START_MEL = 1000.0, 15.0
_MEL_PER_LOG_HERTZ = 27.0 / numpy.log(6.4)


def _hertz_to_mel(frequencies: numpy.ndarray | float) -> numpy.ndarray:
    frequencies = numpy.asarray(frequencies, dtype=numpy.float64)
    linear_mels = frequencies * _LINEAR_MEL_PER_HERTZ
    log_mels = _LOG_START_MEL + numpy.log(numpy.maximum(frequencies, 1e-12) / _LOG_START_HERTZ) * _MEL_PER_LOG_HERTZ
    return numpy.where(frequencies >= _LOG_START_HERTZ, log_mels, linear_mels)


def _mel_to_hertz(mels: numpy.ndarray) -> numpy.ndarray:
    linear_frequencies = mels / _LINEAR_MEL_PER_HERTZ
    log_frequencies = _LOG_START_HERTZ * numpy.exp((mels - _LOG_START_MEL) / _MEL_PER_LOG_HERTZ)
    return numpy.where(mels >= _LOG_START_MEL, log_frequencies, linear_frequencies)
