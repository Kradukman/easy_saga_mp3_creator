"""Tests for telling the improvisations of a rush from the talk around its takes."""

from dataclasses import replace

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.dialog_coverage import measure_dialog_coverage
from easy_saga.core.episode.rushes.dialog_matching import link_clips_to_dialogs
from easy_saga.core.episode.rushes.dialog_takes import list_takes_by_dialog
from easy_saga.core.episode.rushes.improvisation_detection import (
    detect_improvisations,
    has_talk_words,
    is_variation_of_dialog,
)
from easy_saga.core.episode.rushes.rush_transcript import ClipMarks, RushTranscript, TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

# Joe's rush of the example project: the takes of his three dialogs, each followed by improvisations.
_JOE_CLIPS = (
    (5.14, 6.80, "Je prends mon script…"),
    (6.80, 9.08, "Comment cela se fait-il ?"),
    (9.94, 11.02, "Comment ça se fait ?"),
    (12.28, 13.54, "Comment c'est possible ?"),
    (13.94, 17.00, "Toi, mon vieux, mais t'es tellement mort !"),
    (17.50, 19.22, "Toi, mon vieux, je vais te fumer !"),
    (19.94, 20.46, "Tu sais quoi ?"),
    (20.64, 21.20, "T'es mort !"),
    (21.40, 22.04, "T'es mort !"),
    (22.44, 25.14, "Si tu continues à te moquer de moi, ça va pas aller !"),
    (25.96, 28.12, "Arrête de te foutre de ma gueule, sinon ça va mal finir !"),
)
_DIALOG_LINES = (
    DialogLine(2, "Joe", "", "Comment cela se fait-il ?"),
    DialogLine(4, "Marc", "", "Blablabl"),
    DialogLine(6, "Joe", "", "Toi mon vieux, t'es tellement mort !"),
    DialogLine(8, "Marc", "", "Rohlalal t'abuse"),
    DialogLine(10, "Joe", "", "Si tu continues à te moquer de moi, ça ne va pas aller !"),
)
NOT, GOOD, IMPROV = TakeKind.NOT_A_TAKE, TakeKind.GOOD, TakeKind.IMPROVISATION


def _build_transcript(clips=_JOE_CLIPS, voices=None) -> RushTranscript:
    segments = tuple(SubtitleSegment(start, end, text) for start, end, text in clips)
    clip_voices = voices or [1] * len(segments)
    return RushTranscript("joe.wav", "fr", 0, 0, segments, tuple(ClipMarks(voice=voice) for voice in clip_voices))


def _detect(transcript: RushTranscript, embed_texts=None) -> RushTranscript:
    (linked,) = link_clips_to_dialogs((transcript,), _DIALOG_LINES)
    (marked,) = detect_improvisations((linked,), _DIALOG_LINES, embed_texts)
    return marked


def _kinds_and_dialogs(transcript: RushTranscript) -> list[tuple[TakeKind | None, int | None]]:
    return [
        (clip_marks.kind, clip_marks.link.line_index if clip_marks.link else None)
        for clip_marks in transcript.clip_marks
    ]


_EXPECTED_JOE = [
    (NOT, None),  # Je prends mon script… : before the first take
    (GOOD, 2),
    (IMPROV, 2),  # Comment ça se fait ? : a word of its own, no retake after
    (IMPROV, 2),  # Comment c'est possible ?
    (GOOD, 6),
    (IMPROV, 6),  # Toi, mon vieux, je vais te fumer !
    (IMPROV, 6),  # Tu sais quoi ?
    (IMPROV, 6),  # T'es mort ! : only the end of the dialog
    (IMPROV, 6),
    (GOOD, 10),
    (IMPROV, 10),  # Arrête de te foutre de ma gueule…
]


def test_joe_improvises_after_each_take_without_the_text_model():
    assert _kinds_and_dialogs(_detect(_build_transcript())) == _EXPECTED_JOE


def test_the_text_model_keeps_the_same_verdicts_when_the_meaning_follows_the_dialog():
    def embed_close_to_the_first_dialog(texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] if "comment" in text.lower() else [0.6, 0.8] for text in texts]

    assert _kinds_and_dialogs(_detect(_build_transcript(), embed_close_to_the_first_dialog)) == _EXPECTED_JOE


def test_improvisations_are_listed_with_their_dialog_but_never_count_as_takes():
    marked = _detect(_build_transcript())

    assert list_takes_by_dialog((marked,), _DIALOG_LINES) == {
        2: [("joe.wav", 1)],
        6: [("joe.wav", 4)],
        10: [("joe.wav", 9)],
    }
    with_improvisations = list_takes_by_dialog((marked,), _DIALOG_LINES, is_improvisation_included=True)
    assert with_improvisations[6] == [("joe.wav", row) for row in (4, 5, 6, 7, 8)]
    assert {coverage.covered for coverage in measure_dialog_coverage(marked, _DIALOG_LINES).values()} == {3}


def test_a_stopped_take_followed_by_its_retake_stays_a_bad_take():
    clips = ((1.0, 2.0, "Toi mon vieux t'es"), (3.0, 5.0, "Toi mon vieux, t'es tellement mort !"))

    assert _kinds_and_dialogs(_detect(_build_transcript(clips))) == [(TakeKind.BAD, 6), (GOOD, 6)]


def test_talk_a_long_pause_or_another_voice_is_not_a_take():
    clips = (
        (1.0, 3.0, "Comment cela se fait-il ?"),
        (4.0, 5.0, "Pardon, je recommence."),  # words of talk
        (6.0, 7.0, "Eh bien voilà."),  # another voice: the director
        (30.0, 31.0, "Bon, on fait une pause."),  # long pause
        (32.0, 34.0, "Toi mon vieux, t'es tellement mort !"),
    )
    marked = _detect(_build_transcript(clips, voices=[1, 1, 2, 1, 1]))

    assert _kinds_and_dialogs(marked) == [(GOOD, 2), (NOT, None), (NOT, None), (NOT, None), (GOOD, 6)]


def test_the_meaning_saves_an_improvisation_with_a_word_of_talk_and_rejects_an_unrelated_clip():
    clips = (
        (1.0, 3.0, "Comment cela se fait-il ?"),
        (4.0, 5.0, "Encore une fois, comment ?"),  # "encore une": talk, but the meaning is the dialog's
        (6.0, 7.0, "La pizza arrive."),  # no common word, meaning far from the dialog
        (8.0, 10.0, "Toi mon vieux, t'es tellement mort !"),
    )

    def embed_by_topic(texts: list[str]) -> list[list[float]]:
        return [
            [1.0, 0.0] if "comment" in text.lower() else [0.0, 1.0] if "pizza" in text else [0.6, 0.8] for text in texts
        ]

    marked = _detect(_build_transcript(clips), embed_by_topic)

    assert _kinds_and_dialogs(marked) == [(GOOD, 2), (IMPROV, 2), (NOT, None), (GOOD, 6)]


def test_the_user_kind_is_kept():
    transcript = _build_transcript()
    user_marks = replace(transcript.clip_marks[5], kind=TakeKind.BLOOPER, is_kind_set_by_user=True)
    transcript = replace(transcript, clip_marks=(*transcript.clip_marks[:5], user_marks, *transcript.clip_marks[6:]))

    assert _detect(transcript).clip_marks[5].kind == TakeKind.BLOOPER


def test_variations_and_talk_words():
    assert is_variation_of_dialog("Comment ça se fait ?", "Comment cela se fait-il ?")
    assert is_variation_of_dialog("T'es mort !", "Toi mon vieux, t'es tellement mort !")
    assert not is_variation_of_dialog("Toi mon vieux t'es", "Toi mon vieux, t'es tellement mort !")
    assert has_talk_words("Je prends mon script…")
    assert has_talk_words("C'est bon pour toi ?")
    assert not has_talk_words("Arrête de te foutre de ma gueule !")


def test_a_piece_of_a_dialog_to_come_is_left_to_the_user():
    clips = ((1.0, 3.0, "Comment cela se fait-il ?"), (4.0, 4.5, "Tellement !"))

    assert _kinds_and_dialogs(_detect(_build_transcript(clips))) == [(GOOD, 2), (None, None)]
