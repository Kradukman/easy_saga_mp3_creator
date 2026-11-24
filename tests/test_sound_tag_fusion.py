"""Tags chosen from both models' scores: union, weighted, cascade."""

import pytest

from easy_saga.core.application.sound_library.sound_tag_fusion import (
    FusionMode,
    FusionSettings,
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
