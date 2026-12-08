"""The finished episode's heard lines linked to the script's dialogs: in order, joined, shared, cut, added, moved."""

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind
from easy_saga.core.episode.finish.transcript_alignment import AlignmentStatus as Status
from easy_saga.core.episode.finish.transcript_alignment import align_transcript

_DIALOGS = [
    ("Joris", "Allez Ossatueur, on va remporter le tournoi pour la cinquième année consécutive."),
    ("Joëlle", "Votre Ossatueur est devenue maman, regardez derrière elle dans le sable."),
    ("Joris", "Mais je fais comment pour amener Ossatueur au tournoi moi ?"),
    ("Joëlle", "Oui."),
    ("Joris", "Les femelles sont extrêmement protectrices de leurs petits dans la nature."),
    ("Joëlle", "Vous devrez trouver un autre partenaire pour ce championnat."),
    ("Joris", "Oui."),
]


def _dialog_items(dialogs=_DIALOGS) -> list[FinishScriptItem]:
    return [
        FinishScriptItem(order, order, order, SubtitleKind.DIALOG, speaker, text, text)
        for order, (speaker, text) in enumerate(dialogs)
    ]


def _segments(*texts: str) -> list[SubtitleSegment]:
    """Heard lines 3 s long, one after the other with 0.5 s between them."""
    return [SubtitleSegment(index * 3.5, index * 3.5 + 3.0, text) for index, text in enumerate(texts)]


def _align(segments, dialogs=_DIALOGS):
    return align_transcript(_dialog_items(dialogs), segments, get_configuration().finish.alignment)


def _described(lines) -> list[tuple[Status, int | None, tuple[int, ...]]]:
    return [(line.status, line.item_order, line.segment_indexes) for line in lines]


def test_lines_heard_in_order_are_linked_to_their_dialogs():
    segments = _segments(*(text for _speaker, text in _DIALOGS))

    lines = _align(segments)

    assert _described(lines) == [(Status.MATCHED, order, (order,)) for order in range(len(_DIALOGS))]


def test_a_dialog_said_as_two_sentences_takes_both():
    segments = _segments(
        "Allez Ossatueur, on va remporter le tournoi.",
        "Pour la cinquième année consécutive.",
        "Votre Ossatueur est devenue maman, regardez derrière elle dans le sable.",
    )

    lines = _align(segments, _DIALOGS[:2])

    assert _described(lines) == [(Status.MATCHED, 0, (0, 1)), (Status.MATCHED, 1, (2,))]
    assert (lines[0].start_seconds, lines[0].end_seconds) == (0.0, 6.5)


def test_one_sentence_holding_two_dialogs_shares_its_time():
    dialogs = [("Rémi", "Me voilà madame, je cours !"), ("Vieille dame", "Oh merci jeune homme.")]
    segments = [SubtitleSegment(10.0, 14.0, "Me voilà madame, je cours ! Oh merci jeune homme.")]

    lines = _align(segments, dialogs)

    assert _described(lines) == [(Status.MATCHED, 0, (0,)), (Status.MATCHED, 1, (0,))]
    assert lines[0].start_seconds == 10.0 and lines[1].end_seconds == 14.0
    assert lines[0].end_seconds == lines[1].start_seconds


def test_a_cut_dialog_and_an_added_line_are_kept_apart():
    texts = [text for _speaker, text in _DIALOGS]
    segments = _segments(texts[0], "Attends, quelqu'un frappe à la porte du centre.", texts[2], texts[4], texts[5])

    lines = _align(segments)

    described = _described(lines)
    assert (Status.ADDED, None, (1,)) in described
    assert (Status.REMOVED, 1, ()) in described
    assert (Status.MATCHED, 2, (2,)) in described
    removed = next(line for line in lines if line.status is Status.REMOVED and line.item_order == 1)
    assert removed.start_seconds == lines[0].end_seconds  # right after the dialog before it


def test_a_moved_part_is_found_elsewhere():
    texts = [text for _speaker, text in _DIALOGS]
    segments = _segments(texts[4], texts[0], texts[1], texts[2], texts[5])

    lines = _align(segments)

    described = _described(lines)
    assert (Status.MOVED, 4, (0,)) in described or (Status.MOVED, 0, (1,)) in described
    linked_orders = {line.item_order for line in lines if line.status in (Status.MATCHED, Status.MOVED)}
    assert linked_orders >= {0, 1, 2, 4, 5}


def test_a_short_common_answer_is_linked_by_its_place_only():
    texts = [text for _speaker, text in _DIALOGS]
    segments = _segments(texts[2], "Oui.", texts[4], texts[5], "Oui.")

    lines = _align(segments, _DIALOGS)

    described = _described(lines)
    assert (Status.MATCHED, 3, (1,)) in described
    assert (Status.MATCHED, 6, (4,)) in described


def test_nothing_heard_cuts_every_dialog():
    lines = _align([], _DIALOGS[:2])

    assert _described(lines) == [(Status.REMOVED, 0, ()), (Status.REMOVED, 1, ())]


def test_a_dialog_said_in_short_bursts_with_names_heard_otherwise_takes_them_all():
    dialogs = [("Neli", "Karen? Eh Karen! Attends-moi, où est-ce que tu vas?"), ("Karen", "Lâche cette grille.")]
    segments = _segments("Karine !", "Karine !", "Attends-moi, où est-ce que tu vas ?", "Lâche cette grille.")

    lines = _align(segments, dialogs)

    assert _described(lines) == [(Status.MATCHED, 0, (0, 1, 2)), (Status.MATCHED, 1, (3,))]
