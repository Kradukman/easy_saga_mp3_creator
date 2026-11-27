"""Tags chosen from both models' scores: union, weighted, cascade."""

import pytest

from easy_saga.core.application.sound_library.sound_tag_fusion import (
    FusionMode,
    FusionSettings,
    NameEvidence,
    choose_tags,
    get_clap_relative_scores,
)

# A horse on a cobbled street: CED is sure of "Horse", unsure of "Music"; CLAP agrees on the horse, not the music.
TAGGER_SCORES = {"Horse": 0.6, "Clip-clop": 0.2, "Music": 0.1, "Speech": 0.03}
CLAP_SCORES = {"Horse": 0.70, "Clip-clop": 0.66, "hooves": 0.64, "Music": 0.50, "Speech": 0.45}


def test_clap_scores_are_relative_to_the_best_word():
    relative_scores = get_clap_relative_scores({"a": 0.7, "b": 0.625, "c": 0.4})
    assert relative_scores == pytest.approx({"a": 1.0, "b": 0.5, "c": 0.0})
    assert get_clap_relative_scores({}) == {}


def test_cascade_keeps_what_clap_confirms_and_the_own_words_clap_hears():
    settings = FusionSettings(FusionMode.CASCADE, own_words=("hooves", "sword"))
    assert choose_tags(TAGGER_SCORES, CLAP_SCORES, settings) == ["Horse", "Clip-clop", "hooves"]


def test_cascade_keeps_a_label_ced_is_sure_of():
    assert choose_tags({"Speech": 0.8}, {"Rapping": 0.6, "Speech": 0.4}, FusionSettings()) == ["Speech"]


def test_union_takes_each_model_alone():
    tags = choose_tags(TAGGER_SCORES, CLAP_SCORES, FusionSettings(FusionMode.UNION))
    assert set(tags) == {"Horse", "Clip-clop", "hooves"}  # Clip-clop: CED alone; hooves: CLAP alone
    assert choose_tags({"Music": 0.2}, {"Speech": 0.6}, FusionSettings(FusionMode.UNION)) == ["Speech", "Music"]


def test_weighted_mixes_both_scores():
    only_ced = choose_tags(TAGGER_SCORES, CLAP_SCORES, FusionSettings(FusionMode.WEIGHTED, tagger_weight=1.0))
    only_clap = choose_tags(TAGGER_SCORES, CLAP_SCORES, FusionSettings(FusionMode.WEIGHTED, tagger_weight=0.0))
    assert only_ced == ["Horse"]
    assert only_clap == ["Horse", "Clip-clop", "hooves"]


def test_at_most_max_tags_are_kept():
    settings = FusionSettings(FusionMode.UNION, max_tags=2)
    assert choose_tags(TAGGER_SCORES, CLAP_SCORES, settings) == ["Horse", "Clip-clop"]


# Footsteps in snow named "pas_neige": CLAP prefers "Run", CED hears the footsteps; "Zipper" is noise.
SNOW_TAGGER = {"Walk, footsteps": 0.77, "Run": 0.02, "Zipper (clothing)": 0.04, "Sound effect": 0.3}
SNOW_CLAP = {"Run": 0.70, "Walk, footsteps": 0.69, "Crunch": 0.60, "Zipper (clothing)": 0.40}
SNOW_NAME = NameEvidence(
    ("footsteps", "snow"),
    {"Walk, footsteps": 0.76, "Run": 0.66, "Crunch": 0.62, "Zipper (clothing)": 0.72, "Sound effect": 0.3},
)


def test_the_names_words_come_first_unless_a_tag_says_them():
    assert choose_tags(SNOW_TAGGER, SNOW_CLAP, FusionSettings(), SNOW_NAME) == ["snow", "Walk, footsteps", "Run"]


def test_the_name_rescues_a_label_the_sound_supports():
    name = NameEvidence(("glass", "break"), {"Smash, crash": 0.81, "Glass": 0.53})
    tags = choose_tags({"Glass": 0.57, "Smash, crash": 0.16}, {"Glass": 0.7}, FusionSettings(), name)
    assert tags == ["break", "Smash, crash", "Glass"]  # Glass: not close to the name, but CED is sure


def test_a_tag_the_name_does_not_support_needs_sure_models():
    name = NameEvidence(("corridor", "ambience"), {"Inside, small room": 0.84, "Ship": 0.3})
    tagger = {"Inside, small room": 0.12, "Ship": 0.05}
    clap = {"Inside, small room": 0.62, "Ship": 0.55}  # Ship: CLAP relative 0.53, under 0.6
    assert choose_tags(tagger, clap, FusionSettings(), name) == ["corridor", "ambience", "Inside, small room"]


def test_a_name_unrelated_to_the_sound_leaves_the_audio_tags():
    name = NameEvidence(("icon",), {"Flap": 0.3, "Clatter": 0.2})
    tagger, clap = {"Flap": 0.2, "Clatter": 0.1}, {"Flap": 0.6, "Clatter": 0.58}
    assert choose_tags(tagger, clap, FusionSettings(), name) == ["icon", "Flap", "Clatter"]


def test_a_plural_name_word_said_by_a_label_is_not_repeated():
    name = NameEvidence(("birds",), {"Bird": 0.9})
    assert choose_tags({"Bird": 0.8}, {"Bird": 0.7}, FusionSettings(), name) == ["Bird"]
