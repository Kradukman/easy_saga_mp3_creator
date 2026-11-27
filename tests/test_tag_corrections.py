"""The user's tag corrections: on their own sound, spread to close sounds, and the final tags of a sound."""

from pathlib import Path

from easy_saga.core.application.sound_library.library_scan import LibrarySound, SoundAnalysis
from easy_saga.core.application.sound_library.sound_tag_fusion import FusionSettings
from easy_saga.core.application.sound_library.sound_tagging import SoundTagging, make_correction
from easy_saga.core.application.sound_library.tag_corrections import (
    CorrectionExamples,
    TagCorrection,
    apply_corrections,
)

SNOW_VECTOR = (1.0, 0.0, 0.0)
CLOSE_VECTOR = (0.9, 0.42, 0.0)  # cosine 0.906 to SNOW_VECTOR: removals and additions spread
NEAR_VECTOR = (0.86, 0.51, 0.0)  # cosine 0.86: removals spread, additions do not
FAR_VECTOR = (0.0, 1.0, 0.0)
CORRECTION = TagCorrection(added=("crunchy",), removed=("Horse",))


def test_a_sounds_own_correction_always_applies():
    assert apply_corrections(["Walk, footsteps", "horse"], CORRECTION, []) == ["Walk, footsteps", "crunchy"]


def test_close_sounds_learn_removals_and_closer_ones_additions_too():
    examples = CorrectionExamples([(Path("/a.wav"), SNOW_VECTOR, CORRECTION)])
    tags = ["Walk, footsteps", "Horse"]
    assert apply_corrections(tags, None, examples.find_close(Path("/b.wav"), CLOSE_VECTOR)) == [
        "Walk, footsteps",
        "crunchy",
    ]
    assert apply_corrections(tags, None, examples.find_close(Path("/b.wav"), NEAR_VECTOR)) == ["Walk, footsteps"]
    assert examples.find_close(Path("/b.wav"), FAR_VECTOR) == []
    assert examples.find_close(Path("/a.wav"), SNOW_VECTOR) == []  # its own correction is not an example


def test_the_closest_correction_wins_and_the_own_one_last():
    examples = [(0.95, TagCorrection(added=("Horse",))), (0.9, TagCorrection(removed=("Horse",)))]
    assert apply_corrections(["Run"], None, examples) == ["Run", "Horse"]
    assert apply_corrections(["Run"], TagCorrection(removed=("horse",)), examples) == ["Run"]


def test_make_correction_ignores_case_and_no_change():
    assert make_correction(["Run", "Horse"], ["run", "crunchy"]) == TagCorrection(("crunchy",), ("Horse",))
    assert make_correction(["Run"], ["RUN"]) is None


def test_the_final_tags_of_a_sound():
    analysis = SoundAnalysis(("m",), {"Walk, footsteps": 0.8, "Horse": 0.6}, {"Walk, footsteps": 0.7}, CLOSE_VECTOR, 1)
    sound = LibrarySound(Path("/b.wav"), 1, 1, analysis, TagCorrection(added=("snow",)))
    tagging = SoundTagging(FusionSettings(), CorrectionExamples([(Path("/a.wav"), SNOW_VECTOR, CORRECTION)]))
    assert tagging.get_tags_before_own_correction(sound) == ["Walk, footsteps", "crunchy"]
    assert tagging.get_tags(sound) == ["Walk, footsteps", "crunchy", "snow"]
    assert SoundTagging(FusionSettings(), CorrectionExamples([])).get_tags(LibrarySound(Path("/c.wav"), 1)) == []
