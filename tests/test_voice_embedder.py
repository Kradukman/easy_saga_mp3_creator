"""Voice signatures of the clips, with a fake sherpa-onnx model (the real model is not run)."""

import numpy
import pytest
import soundfile

from easy_saga.ml import voice_embedder as voice_embedder_module
from easy_saga.ml.speech_transcriber import TranscriptionCancelledError
from easy_saga.ml.voice_embedder import VoiceEmbedder


class _FakeStream:
    def accept_waveform(self, sample_rate, samples):
        assert sample_rate == 16000
        self.samples = samples

    def input_finished(self):
        pass


class _FakeExtractor:
    """The "signature" of a clip: its length in samples and its loudness."""

    created_with = []

    def __init__(self, config):
        _FakeExtractor.created_with.append(config)

    def create_stream(self):
        return _FakeStream()

    def compute(self, stream):
        return [float(len(stream.samples)), float(numpy.abs(stream.samples).mean()) * 1000]


@pytest.fixture
def embedder(monkeypatch, tmp_path):
    _FakeExtractor.created_with = []
    monkeypatch.setattr(voice_embedder_module.sherpa_onnx, "SpeakerEmbeddingExtractor", _FakeExtractor)
    return VoiceEmbedder(tmp_path / "model.onnx", cpu_thread_count=3)


@pytest.fixture
def rush_path(tmp_path):
    audio_path = tmp_path / "take.wav"
    soundfile.write(str(audio_path), numpy.full(16000 * 4, 0.1, dtype="float32"), 16000)
    return audio_path


def test_each_clip_gets_a_normalised_signature_with_progress(embedder, rush_path):
    progress = []

    signatures = embedder.compute_signatures(
        rush_path, [(0.0, 1.0), (1.0, 3.0), (3.0, 3.01)], progress.append, lambda: False
    )

    assert signatures.shape == (3, 2)
    assert numpy.allclose(numpy.linalg.norm(signatures, axis=1), 1.0)
    assert progress == [33, 67, 100]
    assert _FakeExtractor.created_with[0].num_threads == 3
    assert len(_FakeExtractor.created_with) == 1  # loaded once


def test_cancel_stops_the_signatures(embedder, rush_path):
    with pytest.raises(TranscriptionCancelledError):
        embedder.compute_signatures(rush_path, [(0.0, 1.0)], lambda _percent: None, lambda: True)
