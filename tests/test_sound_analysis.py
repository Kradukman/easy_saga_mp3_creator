"""Both sound models on a real sound (skipped when the sound models are not downloaded)."""

import numpy
import soundfile

from easy_saga.ml.clap_model import ClapModel
from easy_saga.ml.model_files import CED_SOUND_MODEL, CLAP_SOUND_MODEL, get_model_folder
from easy_saga.ml.sound_analysis import KEPT_SCORE_COUNT, analyze_sound
from easy_saga.ml.sound_tagger import SoundTagger


def test_a_sine_tone_is_heard_as_a_sine_wave(real_sound_models_folder, tmp_path):
    sample_rate = 44100
    times = numpy.arange(2 * sample_rate) / sample_rate
    sound_path = tmp_path / "beep.wav"
    soundfile.write(str(sound_path), 0.4 * numpy.sin(2 * numpy.pi * 1000 * times), sample_rate)
    tagger = SoundTagger(get_model_folder(CED_SOUND_MODEL, real_sound_models_folder))
    clap_model = ClapModel(get_model_folder(CLAP_SOUND_MODEL, real_sound_models_folder))
    vocabulary = [*tagger.get_labels(), "beep"]
    scores = analyze_sound(sound_path, tagger, clap_model, clap_model, vocabulary, ["beep", "high tone"])
    assert "Sine wave" in list(scores.tagger_scores)[:5]
    assert "beep" in list(scores.clap_scores)[:10]
    assert len(scores.tagger_scores) == len(scores.clap_scores) == KEPT_SCORE_COUNT
    assert len(scores.clap_vector) == 512
    assert abs(scores.duration_seconds - 2.0) < 0.01
    assert scores.name_label_scores["Sine wave"] > scores.name_label_scores.get("Dog", 0.0)
    assert set(scores.name_label_scores) == set(scores.tagger_scores) | set(scores.clap_scores)
