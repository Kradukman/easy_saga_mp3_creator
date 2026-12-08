"""Which character speaks a line, from its voice: voices learnt from the lines linked with confidence."""

import numpy

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.vectors import normalize
from easy_saga.core.episode.finish.character_voices import build_character_voices, pick_speaker
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind
from easy_saga.core.episode.finish.heard_voices import build_heard_voices
from easy_saga.core.episode.finish.transcript_alignment import AlignedLine, AlignmentStatus

_JOE, _FRANK, _ODD = numpy.array([1.0, 0.0, 0.0]), numpy.array([0.0, 1.0, 0.0]), numpy.array([0.0, 0.0, 1.0])
_ITEMS = [
    FinishScriptItem(0, 0, 0, SubtitleKind.DIALOG, "Joe", "a", "a"),
    FinishScriptItem(1, 1, 1, SubtitleKind.DIALOG, "Frank", "b", "b"),
]


def _rules():
    return get_configuration().finish.voices


def _learn(signatures, similarities=None, length_seconds=2.0):
    """Lines 0, 2, 4… Joe's, 1, 3, 5… Frank's, each linked with the given likeness."""
    segments = [SubtitleSegment(index * 3.0, index * 3.0 + length_seconds, "…") for index in range(len(signatures))]
    aligned = [
        AlignedLine(
            AlignmentStatus.MATCHED, index % 2, (index,), 0, 1, (similarities or [1.0] * len(signatures))[index]
        )
        for index in range(len(signatures))
    ]
    voices = build_heard_voices(numpy.array(signatures), segments, "campplus")
    return build_character_voices(aligned, _ITEMS, segments, voices, _rules())


def test_each_characters_voice_comes_from_its_confident_lines_only():
    voices = _learn([_JOE, _FRANK, _JOE, _FRANK, _JOE, _FRANK, _FRANK], [1, 1, 1, 1, 1, 1, 0.5])

    assert set(voices) == {"Joe", "Frank"}
    assert numpy.allclose(voices["Joe"], _JOE)


def test_too_few_or_too_short_lines_teach_no_voice():
    assert _learn([_JOE, _FRANK, _JOE, _FRANK]) == {}  # two lines each
    assert _learn([_JOE, _FRANK] * 3, length_seconds=0.5) == {}


def test_the_closest_voice_speaks_when_clearly_closer():
    voices = _learn([_JOE, _FRANK] * 3)

    assert pick_speaker(normalize(numpy.array([0.9, 0.2, 0.0])), ["Joe", "Frank"], voices, {}, _rules()) == "Joe"
    assert (
        pick_speaker(normalize(numpy.array([0.7, 0.7, 0.0])), ["Joe", "Frank"], voices, {}, _rules()) is None
    )  # too close
    assert pick_speaker(_ODD, ["Joe", "Frank"], voices, {}, _rules()) is None  # nobody's voice


def test_the_voice_never_decides_between_two_characters_of_one_actor():
    voices = _learn([_JOE, _FRANK] * 3)

    assert pick_speaker(_JOE, ["Joe", "Frank"], voices, {"Joe": "a1", "Frank": "a1"}, _rules()) is None
    assert pick_speaker(_JOE, ["Joe", "Frank"], voices, {"Joe": "a1", "Frank": "a2"}, _rules()) == "Joe"
