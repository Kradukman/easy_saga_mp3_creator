"""Which characters a voice of a rush cannot be playing: the counts, and the casting when it is known."""

from dialog_matching_fixtures import EXCLUSION_DIALOGS, LUCS_TAKES, _transcript
from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.dialog_coverage import (
    find_excluded_speakers,
    is_played_by_another_actor,
    measure_dialog_coverage,
)
from easy_saga.core.episode.rushes.dialog_matching import (
    link_clips_to_dialogs,
)
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

# LUC has 4 dialogs, LEIA 3, HAN 1.
DIALOGS = tuple(DialogLine(2 * index, "LUC", "", f"Luc parle {index}.") for index in range(4)) + (
    DialogLine(10, "LEIA", "", "Leia répond un."),
    DialogLine(12, "LEIA", "", "Leia répond deux."),
    DialogLine(14, "LEIA", "", "Leia répond trois."),
    DialogLine(16, "HAN", "", "Han passe."),
)


def _rush_with_takes_of(*dialogs):
    """A rush (no voices found yet) with one good take of each of these dialogs."""
    segments = tuple(
        SubtitleSegment(index * 3.0, index * 3.0 + 2.0, dialog.text) for index, dialog in enumerate(dialogs)
    )
    marks = tuple(ClipMarks(ClipLink(dialog.line_index, dialog.text), TakeKind.GOOD) for dialog in dialogs)
    return RushTranscript("/rushes/luc.wav", "fr", 1, 1, segments, marks)


def _dialogs_of(speaker, count):
    return [dialog for dialog in DIALOGS if dialog.speaker == speaker][:count]


def test_one_dialog_of_a_character_who_has_three_is_excluded_beside_the_voices_main_character():
    rush = _rush_with_takes_of(*_dialogs_of("LUC", 3), *_dialogs_of("LEIA", 1))  # Leia 1 of 3: 33 %, not stray

    assert find_excluded_speakers(rush, DIALOGS, {}) == {None: frozenset({"LEIA"})}


def test_a_character_with_one_dialog_and_one_covered_well_enough_stay():
    rush = _rush_with_takes_of(*_dialogs_of("LUC", 3), *_dialogs_of("LEIA", 2), *_dialogs_of("HAN", 1))

    assert find_excluded_speakers(rush, DIALOGS, {}) == {}  # Han's only dialog may be his; Leia 2 of 3


def test_the_casting_decides_only_when_both_characters_are_cast():
    rush = _rush_with_takes_of(*_dialogs_of("LUC", 3), *_dialogs_of("LEIA", 3))  # Leia 3 of 3: kept by the counts

    assert find_excluded_speakers(rush, DIALOGS, {"LUC": "francois", "LEIA": "pomme"}) == {None: frozenset({"LEIA"})}
    assert find_excluded_speakers(rush, DIALOGS, {"LEIA": "pomme"}) == {}  # Luc not cast: the counts decide
    single_leia = _rush_with_takes_of(*_dialogs_of("LUC", 3), *_dialogs_of("LEIA", 1))
    assert find_excluded_speakers(single_leia, DIALOGS, {"LUC": "francois", "LEIA": "francois"}) == {}  # one actor


def test_a_character_played_by_another_actor_than_the_voices_main_one():
    coverages = measure_dialog_coverage(_rush_with_takes_of(*_dialogs_of("LUC", 3), *_dialogs_of("LEIA", 3)), DIALOGS)
    casting = {"LUC": "francois", "LEIA": "pomme"}

    assert is_played_by_another_actor(coverages, None, "LEIA", casting)
    assert not is_played_by_another_actor(coverages, None, "LUC", casting)  # the main character itself
    assert not is_played_by_another_actor(coverages, None, "LEIA", {"LEIA": "pomme"})
    assert not is_played_by_another_actor(coverages, 2, "LEIA", casting)  # no clip of hers in voice 2


def test_a_character_with_a_single_dialog_is_never_excluded_by_the_counts():
    single_leia = (DialogLine(4, "LEIA", "SCÈNE 1", "Et maintenant ?"),) + tuple(
        dialog_line for dialog_line in EXCLUSION_DIALOGS if dialog_line.speaker == "LUC"
    )
    rush = _transcript(LUCS_TAKES[0], "Et maintenant ?", LUCS_TAKES[1])
    (linked,) = link_clips_to_dialogs((rush,), single_leia)
    assert find_excluded_speakers(linked, single_leia, {}) == {}  # Leia has one dialog only: it may be hers
