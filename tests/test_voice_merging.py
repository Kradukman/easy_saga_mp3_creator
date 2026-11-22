"""Voices of a rush that may be one person: proposed by the characters they play, merged on the user's answer."""

from easy_saga.core.episode.rushes.rush_transcript import (
    with_voices_said_different,
)
from easy_saga.core.episode.rushes.voice_merging import VoiceSimilarityVerdict, find_similar_voice_pairs
from voice_merging_fixtures import C3PO, DIALOG_LINES, LUKE, _transcript


def test_two_voices_playing_the_same_character_are_probably_one_actor():
    split_actor = _transcript((1, C3PO), (1, C3PO), (1, C3PO), (2, C3PO), (2, None))

    (voice_pair,) = find_similar_voice_pairs(split_actor, DIALOG_LINES)

    assert (voice_pair.first_voice, voice_pair.first_clip_count) == (1, 3)
    assert (voice_pair.second_voice, voice_pair.second_clip_count) == (2, 2)
    assert voice_pair.verdict == VoiceSimilarityVerdict.SAME_ACTOR
    assert voice_pair.list_shared_speakers() == ["C3PO"]


def test_voices_playing_different_characters_are_probably_two_people():
    actor_and_director = _transcript((1, C3PO), (2, LUKE), (1, C3PO), (2, LUKE))

    (voice_pair,) = find_similar_voice_pairs(actor_and_director, DIALOG_LINES)

    assert voice_pair.verdict == VoiceSimilarityVerdict.TWO_PEOPLE
    assert voice_pair.list_shared_speakers() == []


def test_a_voice_set_aside_has_no_known_characters_and_a_pair_said_different_is_not_proposed():
    director_apart = _transcript((1, C3PO), (2, LUKE), outtake_voices=frozenset({2}))
    (voice_pair,) = find_similar_voice_pairs(director_apart, DIALOG_LINES)
    assert voice_pair.verdict == VoiceSimilarityVerdict.UNSURE

    assert find_similar_voice_pairs(with_voices_said_different(director_apart, 2, 1), DIALOG_LINES) == []
