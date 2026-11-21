"""Voices of a rush that may be one person: proposed by the characters they play, merged on the user's answer."""

from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.dialog_matching import list_dialog_lines
from easy_saga.core.episode.rushes.rush_transcript import (
    ClipLink,
    ClipMarks,
    RushTranscript,
    with_voice_as_outtakes,
    with_voices_merged,
    with_voices_said_different,
)
from easy_saga.core.episode.rushes.voice_merging import VoiceSimilarityVerdict, find_similar_voice_pairs
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType

SCRIPT = [
    ScriptElement(ScriptElementType.CHARACTER, "C3PO"),
    ScriptElement(ScriptElementType.DIALOG, "Oh non."),
    ScriptElement(ScriptElementType.CHARACTER, "LUKE"),
    ScriptElement(ScriptElementType.DIALOG, "Vite !"),
]
DIALOG_LINES = list_dialog_lines(analyze_script_elements(SCRIPT, Path("episode.fountain")))
C3PO, LUKE = (ClipLink(dialog_line.line_index, dialog_line.text) for dialog_line in DIALOG_LINES)


def _transcript(*clips, outtake_voices=frozenset()):
    """`clips`: (voice, linked dialog or None) per clip."""
    segments = tuple(SubtitleSegment(row, row + 0.5, "…") for row in range(len(clips)))
    clip_marks = tuple(ClipMarks(link=link, voice=voice) for voice, link in clips)
    return RushTranscript("/rushes/take.wav", "fr", 1, 1, segments, clip_marks, outtake_voices)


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


def test_merged_voices_follow_the_kept_one():
    three_voices = with_voices_said_different(
        _transcript((1, C3PO), (2, C3PO), (3, LUKE), outtake_voices=frozenset({2, 3})), 2, 3
    )

    merged = with_voices_merged(three_voices, merged_voice=2, kept_voice=1)

    assert [clip_marks.voice for clip_marks in merged.clip_marks] == [1, 1, 3]
    assert merged.outtake_voices == frozenset({3})  # voice 2's clips follow voice 1: playing
    assert merged.different_voice_pairs == frozenset()
    assert with_voices_merged(with_voice_as_outtakes(merged, 1, True), 3, 1).outtake_voices == frozenset({1})
