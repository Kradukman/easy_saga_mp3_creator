"""Speech to text, with a fake Whisper model: lines, progress, language, cancel (the real model is not run)."""

from types import SimpleNamespace

import numpy
import pytest
import soundfile

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.ml import speech_transcriber as speech_transcriber_module
from easy_saga.ml.speech_transcriber import SpeechTranscriber, TranscriptionCancelledError


class _FakeWhisperModel:
    created_count = 0

    def __init__(self, model_folder, device, compute_type, cpu_threads=0):
        self.cpu_threads = cpu_threads
        _FakeWhisperModel.created_count += 1
        self.transcribe_options = None

    def transcribe(self, speech_samples, **options):
        assert isinstance(speech_samples, numpy.ndarray)  # decoded by us, never by faster-whisper
        self.transcribe_options = options
        found_segments = (
            SimpleNamespace(start=start, end=end, text=text)
            for start, end, text in ((0.5, 2.0, " Par ici ! "), (5.0, 7.5, " Vite ! "), (8.0, 10.0, " Oh non. "))
        )
        return found_segments, SimpleNamespace(language="fr", duration=10.0)


@pytest.fixture
def rush_path(tmp_path):
    """Ten seconds of audio (the fake model does not listen to it, but it is really decoded)."""
    audio_path = tmp_path / "take.wav"
    soundfile.write(str(audio_path), numpy.zeros(16000 * 10, dtype="float32"), 16000)
    return audio_path


@pytest.fixture
def transcriber(monkeypatch, tmp_path):
    _FakeWhisperModel.created_count = 0
    monkeypatch.setattr(speech_transcriber_module, "WhisperModel", _FakeWhisperModel)
    return SpeechTranscriber(tmp_path / "model")


def test_lines_come_one_by_one_with_progress_and_the_language(transcriber, rush_path):
    found_lines = []
    progress_reports = []

    language, segments = transcriber.transcribe(rush_path, found_lines.append, progress_reports.append, lambda: False)

    assert language == "fr"
    assert segments == (
        SubtitleSegment(0.5, 2.0, "Par ici !"),
        SubtitleSegment(5.0, 7.5, "Vite !"),
        SubtitleSegment(8.0, 10.0, "Oh non."),
    )
    assert found_lines == list(segments)
    assert progress_reports == [20, 75, 100, 100]


def test_a_segment_is_cut_into_its_sentences_with_the_times_of_its_words(monkeypatch, tmp_path, rush_path):
    words = [
        SimpleNamespace(start=0.8, end=1.2, word=" Coupez."),
        SimpleNamespace(start=2.0, end=2.4, word=" Par"),
        SimpleNamespace(start=2.4, end=2.9, word=" ici"),
        SimpleNamespace(start=2.9, end=3.6, word=" !"),
    ]
    one_segment = SimpleNamespace(start=0.8, end=3.6, text=" Coupez. Par ici ! ", words=words)

    class _OneSegmentModel(_FakeWhisperModel):
        def transcribe(self, speech_samples, **options):
            self.transcribe_options = options
            return iter([one_segment]), SimpleNamespace(language="fr", duration=10.0)

    monkeypatch.setattr(speech_transcriber_module, "WhisperModel", _OneSegmentModel)
    transcriber = SpeechTranscriber(tmp_path / "model")

    _language, segments = transcriber.transcribe(rush_path, lambda _line: None, lambda _percent: None, lambda: False)

    assert transcriber._whisper_model.transcribe_options["word_timestamps"] is True
    assert segments == (SubtitleSegment(0.8, 1.2, "Coupez."), SubtitleSegment(2.0, 2.9, "Par ici !"))


def test_cancel_stops_the_transcription(transcriber, rush_path):
    found_lines = []
    with pytest.raises(TranscriptionCancelledError):
        transcriber.transcribe(rush_path, found_lines.append, lambda _percent: None, lambda: bool(found_lines))
    assert len(found_lines) == 1


def test_the_model_is_loaded_once_and_skips_silences(transcriber, rush_path):
    for _ in range(2):
        transcriber.transcribe(rush_path, lambda _segment: None, lambda _percent: None, lambda: False)
    assert _FakeWhisperModel.created_count == 1
    assert transcriber._whisper_model.transcribe_options["vad_filter"] is True
    assert transcriber._whisper_model.transcribe_options["language"] is None  # detected per rush
    assert transcriber._whisper_model.transcribe_options["vad_parameters"]["threshold"] == 0.3  # keeps cries
    assert "Argh" in transcriber._whisper_model.transcribe_options["initial_prompt"]


def test_the_model_uses_the_cores_it_is_given(monkeypatch, tmp_path, rush_path):
    monkeypatch.setattr(speech_transcriber_module, "WhisperModel", _FakeWhisperModel)
    transcriber = SpeechTranscriber(tmp_path / "model", cpu_thread_count=3)

    transcriber.transcribe(rush_path, lambda _segment: None, lambda _percent: None, lambda: False)

    assert transcriber._whisper_model.cpu_threads == 3


def test_a_one_language_model_forces_its_language(monkeypatch, tmp_path, rush_path):
    monkeypatch.setattr(speech_transcriber_module, "WhisperModel", _FakeWhisperModel)
    english_transcriber = SpeechTranscriber(tmp_path / "model", forced_language="en")
    english_transcriber.transcribe(rush_path, lambda _segment: None, lambda _percent: None, lambda: False)
    assert english_transcriber._whisper_model.transcribe_options["language"] == "en"


def test_the_real_model_transcribes_a_real_file(real_speech_model_folder, tmp_path):
    """The whole pipeline with the downloaded model (skipped when it is not downloaded)."""
    audio_path = tmp_path / "tone.mp3"
    tone = 0.3 * numpy.sin(2 * numpy.pi * 220 * numpy.arange(44100 * 3) / 44100)
    soundfile.write(str(audio_path), numpy.stack([tone, tone], axis=1).astype("float32"), 44100)
    progress_reports = []

    language, segments = SpeechTranscriber(real_speech_model_folder).transcribe(
        audio_path, lambda _segment: None, progress_reports.append, lambda: False
    )

    assert isinstance(language, str) and language
    assert isinstance(segments, tuple)
    assert progress_reports[-1] == 100


def test_a_finished_episode_is_transcribed_without_the_voice_filter(transcriber, rush_path):
    transcriber.transcribe(rush_path, lambda _line: None, lambda _percent: None, lambda: False)
    rush_options = transcriber.load_model().transcribe_options

    transcriber.transcribe(rush_path, lambda _line: None, lambda _percent: None, lambda: False, is_voice_filtered=False)
    episode_options = transcriber.load_model().transcribe_options

    assert rush_options["vad_filter"] and rush_options["vad_parameters"]
    assert not episode_options["vad_filter"] and episode_options["vad_parameters"] is None


def test_a_dictated_phrase_is_one_text_in_the_asked_language(transcriber):
    phrase_text = transcriber.transcribe_phrase(numpy.zeros(16000, dtype="float32"), "fr", "Type Personnage Joe.")
    assert phrase_text == "Par ici ! Vite ! Oh non."
    options = transcriber._whisper_model.transcribe_options
    assert options["language"] == "fr"
    assert options["initial_prompt"] == "Type Personnage Joe."
    assert "vad_filter" not in options  # the phrase was already cut at the speaker's pause


def test_a_one_language_model_forces_its_language_for_a_phrase_too(monkeypatch, tmp_path):
    monkeypatch.setattr(speech_transcriber_module, "WhisperModel", _FakeWhisperModel)
    english_transcriber = SpeechTranscriber(tmp_path / "model", forced_language="en")
    english_transcriber.transcribe_phrase(numpy.zeros(16000, dtype="float32"), "fr", "")
    assert english_transcriber._whisper_model.transcribe_options["language"] == "en"


class _GpuFailingWhisperModel(_FakeWhisperModel):
    """Loads on the GPU, but fails there when `fails_on_gpu_load`; runs fail on the GPU when `fails_on_gpu_run`."""

    fails_on_gpu_load = False
    fails_on_gpu_run = False
    devices_created: list[str] = []

    def __init__(self, model_folder, device, compute_type, cpu_threads=0):
        _GpuFailingWhisperModel.devices_created.append(device)
        if device == "mps" and _GpuFailingWhisperModel.fails_on_gpu_load:
            raise RuntimeError("Metal backend not available")
        super().__init__(model_folder, device, compute_type, cpu_threads)
        self.device = device

    def transcribe(self, speech_samples, **options):
        if self.device == "mps" and _GpuFailingWhisperModel.fails_on_gpu_run:
            raise RuntimeError("Metal kernel failed")
        return super().transcribe(speech_samples, **options)


@pytest.fixture
def gpu_transcriber(monkeypatch, tmp_path):
    """A transcriber on a computer with a GPU, whose model can be told to fail there."""
    _GpuFailingWhisperModel.fails_on_gpu_load = False
    _GpuFailingWhisperModel.fails_on_gpu_run = False
    _GpuFailingWhisperModel.devices_created = []
    monkeypatch.setattr(speech_transcriber_module, "WhisperModel", _GpuFailingWhisperModel)
    monkeypatch.setattr(speech_transcriber_module, "_count_gpu_devices", lambda: 1)
    return SpeechTranscriber(tmp_path / "model")


def test_the_model_runs_on_the_gpu_when_there_is_one(gpu_transcriber):
    gpu_transcriber.transcribe_phrase(numpy.zeros(16000, dtype="float32"), "fr", "")
    assert _GpuFailingWhisperModel.devices_created == ["mps"]
    assert gpu_transcriber._whisper_model.transcribe_options["beam_size"] == 1  # a phrase: greedy, quicker


def test_a_model_the_gpu_cannot_load_is_loaded_on_the_cpu(gpu_transcriber):
    _GpuFailingWhisperModel.fails_on_gpu_load = True
    assert (
        gpu_transcriber.transcribe_phrase(numpy.zeros(16000, dtype="float32"), "fr", "") == "Par ici ! Vite ! Oh non."
    )
    assert _GpuFailingWhisperModel.devices_created == ["mps", "cpu"]


def test_a_phrase_that_fails_on_the_gpu_is_done_again_on_the_cpu(gpu_transcriber):
    _GpuFailingWhisperModel.fails_on_gpu_run = True
    assert (
        gpu_transcriber.transcribe_phrase(numpy.zeros(16000, dtype="float32"), "fr", "") == "Par ici ! Vite ! Oh non."
    )
    gpu_transcriber.transcribe_phrase(numpy.zeros(16000, dtype="float32"), "fr", "")
    assert _GpuFailingWhisperModel.devices_created == ["mps", "cpu"]  # the CPU is kept from then on


def test_a_file_that_fails_on_the_gpu_is_done_again_on_the_cpu(gpu_transcriber, rush_path):
    _GpuFailingWhisperModel.fails_on_gpu_run = True
    found_lines = []
    _language, segments = gpu_transcriber.transcribe(
        rush_path, found_lines.append, lambda _percent: None, lambda: False
    )
    assert len(segments) == 3
    assert found_lines == list(segments)  # each line given once


def test_without_a_gpu_the_model_runs_on_the_cpu(monkeypatch, tmp_path):
    _GpuFailingWhisperModel.devices_created = []
    monkeypatch.setattr(speech_transcriber_module, "WhisperModel", _GpuFailingWhisperModel)
    monkeypatch.setattr(speech_transcriber_module, "_count_gpu_devices", lambda: 0)
    SpeechTranscriber(tmp_path / "model").transcribe_phrase(numpy.zeros(16000, dtype="float32"), "fr", "")
    assert _GpuFailingWhisperModel.devices_created == ["cpu"]
