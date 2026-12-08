"""The script's sounds placed in the finished episode: heard as a line, found in a silence, or guessed."""

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind
from easy_saga.core.episode.finish.non_spoken_placement import PlacementStatus, place_sounds
from easy_saga.core.episode.finish.transcript_alignment import AlignedLine, AlignmentStatus


def _item(order: int, kind: SubtitleKind, speaker: str = "", text: str = "") -> FinishScriptItem:
    is_dialog = kind is SubtitleKind.DIALOG
    return FinishScriptItem(
        order, order, order, kind, speaker, text if is_dialog else "", text, "" if is_dialog else text
    )


# Script: dialog 0, Ossatueur's cry 1, dialog 2, explosion 3, dialog 4.
_ITEMS = [
    _item(0, SubtitleKind.DIALOG, "Joris", "Bravo Ossatueur !"),
    _item(1, SubtitleKind.CHARACTER_SOUND, "Ossatueur", "Cri de victoire"),
    _item(2, SubtitleKind.DIALOG, "Joris", "On a gagné le tournoi !"),
    _item(3, SubtitleKind.SOUND_DESIGN, "", "explosion sourde"),
    _item(4, SubtitleKind.DIALOG, "Joris", "Qu'est-ce que c'était ?"),
]


def _matched(order: int, start: float, end: float, segment_index: int) -> AlignedLine:
    return AlignedLine(AlignmentStatus.MATCHED, order, (segment_index,), start, end, 1.0)


class _FakeScorer:
    """Hears the explosion at 25 s, nothing else."""

    def __init__(self) -> None:
        self.asked: list[tuple[float, float, str]] = []

    def score_windows(self, start_seconds: float, end_seconds: float, sound_text: str) -> list[tuple[float, float]]:
        self.asked.append((start_seconds, end_seconds, sound_text))
        windows = []
        window_start = start_seconds
        while window_start < end_seconds:
            is_explosion = "explosion" in sound_text and abs(window_start - 25.0) < 0.1
            windows.append((window_start, 0.9 if is_explosion else 0.0))
            window_start += 0.5
        return windows


def _place(segments, aligned_lines, scorer=None):
    return place_sounds(_ITEMS, aligned_lines, segments, scorer, get_configuration().finish.placement)


def test_a_cry_written_by_the_speech_to_text_is_the_character_sound():
    segments = [
        SubtitleSegment(0.0, 2.0, "Bravo Ossatueur !"),
        SubtitleSegment(3.0, 4.0, "Aaaah !"),
        SubtitleSegment(6.0, 8.0, "On a gagné le tournoi !"),
        SubtitleSegment(30.0, 32.0, "Qu'est-ce que c'était ?"),
    ]
    aligned = [
        _matched(0, 0.0, 2.0, 0),
        AlignedLine(AlignmentStatus.ADDED, None, (1,), 3.0, 4.0, heard_text="Aaaah !"),
        _matched(2, 6.0, 8.0, 2),
        _matched(4, 30.0, 32.0, 3),
    ]

    placed = _place(segments, aligned, _FakeScorer())

    cry, explosion = placed
    assert (cry.item_order, cry.status, cry.segment_index) == (1, PlacementStatus.HEARD, 1)
    assert (cry.start_seconds, cry.end_seconds) == (3.0, 4.0)
    assert (explosion.item_order, explosion.status, explosion.start_seconds) == (3, PlacementStatus.FOUND, 25.0)


def test_sounds_are_listened_for_only_in_the_silences_between_their_dialogs():
    segments = [SubtitleSegment(6.0, 8.0, "On a gagné le tournoi !"), SubtitleSegment(30.0, 32.0, "Qu'est-ce ?")]
    aligned = [_matched(2, 6.0, 8.0, 0), _matched(4, 30.0, 32.0, 1)]
    scorer = _FakeScorer()

    _place(segments, aligned, scorer)

    explosion_windows = [(start, end) for start, end, text in scorer.asked if "explosion" in text]
    assert explosion_windows == [(8.0, 30.0)]


def test_without_the_sound_models_a_sound_is_guessed_in_the_first_silence():
    segments = [SubtitleSegment(0.0, 2.0, "Bravo Ossatueur !"), SubtitleSegment(6.0, 8.0, "On a gagné le tournoi !")]
    aligned = [_matched(0, 0.0, 2.0, 0), _matched(2, 6.0, 8.0, 1)]

    placed = _place(segments, aligned)

    assert (placed[0].status, placed[0].start_seconds) == (PlacementStatus.GUESSED, 2.0)
    assert (placed[1].status, placed[1].start_seconds) == (PlacementStatus.GUESSED, 8.0)


def test_two_sounds_between_the_same_dialogs_keep_their_order():
    items = [
        _item(0, SubtitleKind.DIALOG, "Joris", "Bravo !"),
        _item(1, SubtitleKind.SOUND_DESIGN, "", "porte"),
        _item(2, SubtitleKind.SOUND_DESIGN, "", "pas"),
        _item(3, SubtitleKind.DIALOG, "Joris", "Entrez."),
    ]
    segments = [SubtitleSegment(0.0, 2.0, "Bravo !"), SubtitleSegment(10.0, 11.0, "Entrez.")]
    aligned = [_matched(0, 0.0, 2.0, 0), _matched(3, 10.0, 11.0, 1)]

    placed = place_sounds(items, aligned, segments, None, get_configuration().finish.placement)

    assert placed[0].start_seconds < placed[1].start_seconds
