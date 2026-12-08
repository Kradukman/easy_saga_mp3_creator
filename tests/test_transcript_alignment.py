"""The finished episode's heard lines linked to the script's dialogs: in order, joined, shared, cut, added, moved."""

import math

import pytest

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


_EXCHANGE = [
    ("Joe", "Hello Frank. I'm so happy to be here. Are you ready to give me one of your famous whisky?"),
    ("Frank", "Good evening my old friend. Good to see you Joe."),
    ("Joe", "Then pour me a glass, old friend."),
]


def _parts(lines) -> list[tuple[Status, int | None, tuple[int, ...], tuple[int, int] | None]]:
    return [(line.status, line.item_order, line.segment_indexes, line.part) for line in lines]


def test_an_exchange_said_in_parts_links_each_part_to_its_dialog():
    segments = _segments(
        "Hello Frank.",
        "Good evening my old friend.",
        "I'm so happy to be here.",
        "Good to see you Joe.",
        "Are you ready to give me one of your famous whisky?",
        "Then pour me a glass, old friend.",
    )

    lines = _align(segments, _EXCHANGE)

    assert _parts(lines) == [
        (Status.MATCHED, 0, (0,), (0, 1)),
        (Status.MATCHED, 1, (1,), (0, 4)),
        (Status.MATCHED, 0, (2,), (2, 8)),
        (Status.MATCHED, 1, (3,), (5, 9)),
        (Status.MATCHED, 0, (4,), (9, 19)),
        (Status.MATCHED, 2, (5,), None),
    ]


def test_a_long_speech_cut_by_lines_not_in_the_script_and_another_characters_line():
    # Shaped like the opening of a real episode: the server's speech heard in parts, two lines added by the actors
    # and the customer's line between them.
    dialogs = [
        ("Server", "Come on, no fuss! It's the shortage, take the meal that comes. Next! Ah, there you are! Here."),
        ("Karen", "Hello... Is it real seaweed?"),
        ("Server", "Yep. Grown right next door."),
    ]
    segments = _segments(
        "Come on, come on, no fuss!",
        "It's the shortage, take the meal that comes.",
        "Next!",
        "Oh, Mathieu!",
        "Hi!",
        "Ah, there you are! Here.",
        "Is it real seaweed?",
        "Yep. Grown right next door.",
    )

    lines = _align(segments, dialogs)

    server_lines = [line.segment_indexes for line in lines if line.item_order == 0]
    assert (5,) in server_lines  # the end of the speech, after the two added lines
    assert [line.segment_indexes for line in lines if line.status is Status.ADDED] == [(3,), (4,)]
    assert {line.item_order for line in lines if line.status is Status.MATCHED} == {0, 1, 2}


def test_a_dialog_said_in_one_run_has_no_part():
    lines = _align(_segments(*(text for _speaker, text in _DIALOGS[:3])), _DIALOGS[:3])

    assert all(line.part is None for line in lines)


def test_a_line_saying_an_earlier_part_after_a_later_one_stays_added():
    segments = _segments(
        "Are you ready to give me one of your famous whisky?", "Good evening my old friend.", "Hello Frank."
    )

    lines = _align(segments, _EXCHANGE[:2])

    assert (Status.ADDED, None, (2,), None) in _parts(lines)


def test_a_far_dialog_is_never_taken_for_a_part():
    far_dialogs = [*_EXCHANGE, *[("Nobody", f"Unrelated line number {number}.") for number in range(10)]]
    far_dialogs.append(("Joe", "Hello Frank, you old rascal, how have you been all these long years?"))
    segments = _segments("Then pour me a glass, old friend.", "Unrelated line number 0.", "Hello Frank.")

    lines = _align(segments, far_dialogs)

    assert all(line.item_order != len(far_dialogs) - 1 for line in lines if line.status is Status.MATCHED)


def test_a_dialog_heard_as_short_lines_is_measured_once_they_are_combined():
    # "Yes !" alone, then with "Ha ha !", is less alike than before; the three combined are said alike.
    dialogs = [("Annonceur", "Et c'est Joris qui remporte ce duel !"), ("Joris", "YES HAHA, bravo Ossatueur !")]
    segments = [
        SubtitleSegment(15.4, 21.3, "Et c'est Joris qui remporte ce duel !"),
        SubtitleSegment(21.4, 21.7, "Yes !"),
        SubtitleSegment(22.0, 22.4, "Ha ha !"),
        SubtitleSegment(22.6, 23.7, "Bravo Satueur !"),
    ]

    lines = _align(segments, dialogs)

    assert _described(lines) == [(Status.MATCHED, 0, (0,)), (Status.MATCHED, 1, (1, 2, 3))]


def test_a_dialog_heard_in_bits_between_two_linked_dialogs_skips_the_sound_between_them():
    dialogs = [
        ("Annonceur", "Et c'est Joris qui remporte ce duel grâce à son fidèle Ossatueur !"),
        ("Joris", "YES HAHA, bravo Ossatueur !"),
        ("Joris", "Allez Ossatueur, t'es prête ? On va remporter le tournoi !"),
    ]
    segments = [
        SubtitleSegment(15.4, 21.3, "Et c'est Joris qui remporte ce duel grâce à son fidèle Ossatueur !"),
        SubtitleSegment(21.4, 21.7, "Yes !"),
        SubtitleSegment(21.8, 21.9, "Applaudissements du public"),
        SubtitleSegment(22.0, 22.4, "Ha ha !"),
        SubtitleSegment(22.6, 23.7, "Bravo Satueur !"),
        SubtitleSegment(29.6, 31.1, "Allez Ossatueur, t'es prête ? On va remporter le tournoi !"),
    ]

    lines = _align(segments, dialogs)

    joris = next(line for line in lines if line.item_order == 1)
    assert (joris.status, joris.segment_indexes) == (Status.MATCHED, (1, 3, 4))
    assert (joris.start_seconds, joris.end_seconds, joris.heard_text) == (21.4, 23.7, "Yes ! Ha ha ! Bravo Satueur !")
    assert [line.segment_indexes for line in lines if line.status is Status.ADDED] == [(2,)]


def test_a_call_misheard_after_its_first_words_is_found_whole_with_the_voices():
    """Rémi sans Amis 6: Vieille dame calls twice far away, Rémi answers, then her longer call is misheard."""
    dialogs = [
        ("Vieille dame", "AU SECOURS !"),
        ("Rémi", "OH ! Une dame en détresse ! Léo, ce n’est que partie remise."),
        ("Vieille dame", "AU SECOURS ! QUELQU’UN ! À L’AIDE !"),
        ("Rémi", "Me voilà madame ! Je cours, je vole !"),
    ]
    segments = _segments(
        "Au secours!",
        "Au secours!",
        "Oh! Une dame en détresse! Léo, ce n'est que partie remise.",
        "Au secours!",
        "Qu'est-ce qu'il y a ?",
        "Allez !",
        "Me voilà, madame ! Je cours ! Je vole !",
    )
    voices = {4: "Vieille dame"}

    lines = align_transcript(
        _dialog_items(dialogs),
        segments,
        get_configuration().finish.alignment,
        make_line_voice=lambda _lines, _dialogs: voices.get,
    )

    call = next(line for line in lines if line.item_order == 2)
    assert (call.status, call.segment_indexes, call.part) == (Status.MATCHED, (3, 4, 5), None)
    assert [line.segment_indexes for line in lines if line.status is Status.ADDED] == [(0,)]  # a repeat


def _embed_by_topic(texts: list[str]) -> list[list[float]]:
    """A stand-in for the text model: texts naming the same thing point the same way."""
    vectors = []
    for text in texts:
        vector = [1.0 if topic in text.lower() else 0.0 for topic in ("madame", "secours", "beau")] + [0.1]
        length = math.sqrt(sum(value * value for value in vector))
        vectors.append([value / length for value in vector])
    return vectors


@pytest.mark.parametrize(
    ("heard_text", "expected_status"),
    [
        ("Tenez bon madame, j'arrive !", Status.VARIED),  # reworded (0.17 alike by words): the words heard shown
        ("J'arrive madame, je fonce !", Status.MATCHED),  # 0.33 alike: misheard, the script's text shown
    ],
)
def test_a_dialog_said_in_other_words_between_two_linked_dialogs_is_a_variation(heard_text, expected_status):
    dialogs = [
        ("Rémi", "OH ! Une dame en détresse ! Léo, ce n’est que partie remise."),
        ("Rémi", "Me voilà madame ! Je cours, je vole !"),
        ("Vieille dame", "Oooh mon pauvre Munster… Que t’ont-il fait…? Bouhouhou…"),
    ]
    segments = _segments(
        "Oh! Une dame en détresse! Léo, ce n'est que partie remise.",
        heard_text,
        "Oh, mon pauvre Munster ! Que t'ont-ils fait ?",
    )
    rules = get_configuration().finish.alignment

    lines = align_transcript(_dialog_items(dialogs), segments, rules, embed_texts=_embed_by_topic)

    assert [(line.status, line.item_order) for line in lines] == [
        (Status.MATCHED, 0),
        (expected_status, 1),
        (Status.MATCHED, 2),
    ]
    without_model = align_transcript(_dialog_items(dialogs), segments, rules)
    assert [line.status for line in without_model if line.segment_indexes == (1,)] == [Status.ADDED]
