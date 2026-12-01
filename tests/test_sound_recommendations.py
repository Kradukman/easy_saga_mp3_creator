"""The sounds proposed for a sound cue: the ranking of the library, the user's choices, saving them with the episode."""

import pytest

from easy_saga.core.episode.sound_design.library_sound_ranking import (
    SIMILAR_ENOUGH,
    CandidateSound,
    rank_library_sounds,
)
from easy_saga.core.episode.sound_design.sound_recommendations import (
    CueRecommendations,
    RecommendedSound,
    find_cue_recommendations,
    put_cue_recommendations,
    sound_recommendations_from_json,
    sound_recommendations_to_json,
)

DOOR, STEPS, RAIN = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)


def _sound(path, audio_vector, *word_vectors):
    return CandidateSound(path, audio_vector, tuple(word_vectors))


CANDIDATES = [
    _sound("rain.wav", RAIN, RAIN),
    _sound("door_creak.wav", DOOR, DOOR),
    _sound("door_far.wav", (0.8, 0.0, 0.6), DOOR),
    _sound("steps.wav", STEPS, STEPS),
    _sound("steps_snow.wav", (0.0, 0.9, 0.436), STEPS),
]


def test_the_closest_sounds_first_and_never_a_sound_far_from_the_cue():
    found = rank_library_sounds([list(DOOR)], CANDIDATES, set(), 3)
    assert [path for path, _score in found] == ["door_creak.wav", "door_far.wav"]  # the others are too far
    assert all(score >= SIMILAR_ENOUGH for _path, score in found)


def test_each_word_of_the_cue_has_its_sound_in_turn():
    found = rank_library_sounds([list(STEPS), list(DOOR)], CANDIDATES, set(), 3)
    assert [path for path, _score in found] == ["steps.wav", "door_creak.wav", "steps_snow.wav"]


def test_suggest_others_leaves_out_the_listed_sounds_and_finds_nothing_when_none_is_close():
    assert [path for path, _ in rank_library_sounds([list(DOOR)], CANDIDATES, {"door_creak.wav"}, 3)] == [
        "door_far.wav"
    ]
    assert rank_library_sounds([list(DOOR)], CANDIDATES, {"door_creak.wav", "door_far.wav"}, 3) == []


def test_suggesting_again_keeps_the_users_sounds_and_choices():
    cue = CueRecommendations(4, "Bruit de porte").with_suggestions([("a.wav", 0.8), ("b.wav", 0.7)])
    assert [sound.to_use for sound in cue.sounds] == [True, True]  # to use by default
    cue = cue.with_to_use("a.wav", False).with_added(["mine.wav"])

    cue = cue.with_suggestions([("c.wav", 0.9), ("a.wav", 0.8)])

    assert cue.sounds == (
        RecommendedSound("mine.wav", None),
        RecommendedSound("c.wav", 0.9),
        RecommendedSound("a.wav", 0.8, to_use=False),
    )
    assert cue.count_to_use() == 2


def test_a_listed_sound_the_user_adds_becomes_the_users_in_its_place():
    cue = CueRecommendations(4, "Bruit de porte").with_suggestions([("a.wav", 0.8), ("b.wav", 0.7)])
    cue = cue.with_to_use("a.wav", False).with_added(["a.wav", "a.wav"])
    assert cue.sounds == (RecommendedSound("a.wav", None), RecommendedSound("b.wav", 0.7))
    assert cue.with_suggestions([("c.wav", 0.9)]).list_paths() == ["a.wav", "c.wav"]


def test_a_removed_sound_is_remembered_and_more_sounds_go_after_the_listed_ones():
    cue = CueRecommendations(4, "Bruit de porte").with_suggestions([("a.wav", 0.8)]).without("a.wav")
    assert cue.sounds == () and cue.removed_paths == ("a.wav",)
    cue = cue.with_more([("b.wav", 0.7)]).with_more([("b.wav", 0.7), ("c.wav", 0.65)])
    assert cue.list_paths() == ["b.wav", "c.wav"]


@pytest.mark.parametrize(
    ("line_index", "line_text", "expected_index"),
    [
        (10, "Bruit de porte", 10),  # same line
        (12, "Bruit de porte", 10),  # lines were added above: the nearest one with the text
        (10, "Bruit de pas", None),  # the text changed: not this cue's any more
    ],
)
def test_a_cue_finds_its_recommendations_by_its_line(line_index, line_text, expected_index):
    saved = (CueRecommendations(10, "Bruit de porte"), CueRecommendations(30, "Bruit de porte"))
    found = find_cue_recommendations(saved, line_index, line_text)
    assert (found.line_index if found else None) == expected_index


def test_saving_a_cue_replaces_the_one_found_for_it():
    saved = (CueRecommendations(10, "Bruit de porte"), CueRecommendations(30, "Ambiance bar"))
    updated = put_cue_recommendations(saved, CueRecommendations(12, "Bruit de porte", (RecommendedSound("a", 0.7),)))
    assert [(cue.line_index, cue.line_text) for cue in updated] == [(30, "Ambiance bar"), (12, "Bruit de porte")]


def test_round_trip_and_an_episode_saved_before_has_none():
    saved = (
        CueRecommendations(
            3, "Coup de feu", (RecommendedSound("/a.wav", 0.71), RecommendedSound("/b.wav", None, False)), ("/c.wav",)
        ),
    )
    assert sound_recommendations_from_json(sound_recommendations_to_json(saved)) == saved
    assert sound_recommendations_from_json(None) == ()


def test_two_cues_on_one_script_line_keep_their_own_sounds():
    door = CueRecommendations(3, "porte", (RecommendedSound("/door.wav", 0.8),))
    steps = CueRecommendations(3, "pas", (RecommendedSound("/steps.wav", 0.8),))
    saved = put_cue_recommendations(put_cue_recommendations((), door), steps)
    saved = sound_recommendations_from_json(sound_recommendations_to_json(saved))

    assert find_cue_recommendations(saved, 3, "porte") == door
    assert find_cue_recommendations(saved, 5, "pas") == steps  # the line has moved
    changed = put_cue_recommendations(saved, door.with_to_use("/door.wav", False))
    assert len(changed) == 2 and find_cue_recommendations(changed, 3, "pas") == steps
