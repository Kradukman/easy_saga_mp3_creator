"""The gaps between two dialogs linked in order: the lines left there, grouped in every way, are the dialogs missing."""

import math
from dataclasses import replace

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.gap_filling import GapAnchor, GapMeaning, GapScript, fill_gaps
from easy_saga.core.episode.rushes.dialog_matching import normalize_words

_DIALOGS = [
    ("Annonceur", "Et c'est Joris qui remporte ce duel !"),
    ("Joris", "YES HAHA, bravo Ossatueur !"),
    ("Joris", "Allez Ossatueur, t'es prête ?"),
]


def _script(heard_lines: list[str], dialogs=_DIALOGS) -> GapScript:
    return GapScript(
        heard_lines,
        [normalize_words(text) for text in heard_lines],
        [text for _speaker, text in dialogs],
        [speaker for speaker, _text in dialogs],
    )


def _fill(heard_lines, anchors, dialogs=_DIALOGS, line_voice=None, rules=None, part_lines=None, meaning=None):
    rules = rules or get_configuration().finish.alignment
    used = {anchor_line for anchor in anchors for anchor_line in range(anchor.first_segment, anchor.last_segment + 1)}
    used |= {line for lines in (part_lines or {}).values() for line in lines}
    used_dialogs = {anchor.dialog_index for anchor in anchors} | set(part_lines or {})
    script = _script(heard_lines, dialogs)
    return fill_gaps(script, anchors, used, used_dialogs, rules, line_voice, part_lines, meaning)


_HEARD = [
    "Et c'est Joris qui remporte ce duel !",  # anchor
    "Yes !",
    "Applaudissements du public",  # a sound heard as words
    "Ha ha !",
    "Bravo Satueur !",
    "Allez Ossatueur, t'es prête ?",  # anchor
]
_ANCHORS = [GapAnchor(0, 0, 0), GapAnchor(5, 5, 2)]


def test_a_dialog_heard_in_bits_with_a_sound_between_is_found_in_its_gap():
    (found,) = _fill(_HEARD, _ANCHORS)

    assert (found.dialog_index, found.segment_indexes) == (1, (1, 3, 4))  # the sound skipped
    assert found.similarity > 0.9


def test_two_missing_dialogs_one_after_the_other_take_their_own_lines():
    dialogs = [
        ("Annonceur", "Et c'est Joris qui remporte ce duel !"),
        ("Joris", "YES HAHA, bravo Ossatueur !"),
        ("Annonceur", "Quelle finale, mesdames et messieurs !"),
        ("Joris", "Allez Ossatueur, t'es prête ?"),
    ]
    heard = [*_HEARD[:5], "Clameur", "Quelle finale mesdames", "et messieurs !", "Allez Ossatueur, t'es prête ?"]

    found = _fill(heard, [GapAnchor(0, 0, 0), GapAnchor(8, 8, 3)], dialogs)

    assert [(link.dialog_index, link.segment_indexes) for link in found] == [(1, (1, 3, 4)), (2, (6, 7))]


def test_a_line_of_another_characters_voice_is_never_in_the_dialog():
    voices = {3: "Annonceur"}  # "Ha ha !" said by the announcer

    (found,) = _fill(_HEARD, _ANCHORS, line_voice=voices.get)

    assert 3 not in found.segment_indexes


def test_lines_like_no_missing_dialog_and_too_big_gaps_are_left():
    unrelated = ["Et c'est Joris qui remporte ce duel !", "Bon appétit", "Allez Ossatueur, t'es prête ?"]
    assert _fill(unrelated, [GapAnchor(0, 0, 0), GapAnchor(2, 2, 2)]) == []

    small_gaps = replace(get_configuration().finish.alignment, gap_largest_lines=2)
    assert _fill(_HEARD, _ANCHORS, rules=small_gaps) == []


_CALL_DIALOGS = [
    ("Rémi", "OH ! Une dame en détresse ! Léo, ce n’est que partie remise."),
    ("Vieille dame", "AU SECOURS ! QUELQU’UN ! À L’AIDE !"),
    ("Rémi", "Me voilà madame ! Je cours, je vole !"),
]
_CALL_HEARD = [
    "Oh! Une dame en détresse! Léo, ce n'est que partie remise.",  # anchor
    "Au secours!",
    "Qu'est-ce qu'il y a ?",  # "QUELQU'UN ! À L'AIDE !" misheard: no grouping 0.5 alike
    "Allez !",
    "Me voilà, madame ! Je cours ! Je vole !",  # anchor
]
_CALL_ANCHORS = [GapAnchor(0, 0, 0), GapAnchor(4, 4, 2)]


def _old_lady_voice(*other_voices: tuple[int, str]):
    """Line 2 clearly Vieille dame's voice, the others not sure (unless given)."""
    voices = {2: "Vieille dame", **dict(other_voices)}
    return lambda line: voices.get(line)


def test_the_only_dialog_of_a_gap_takes_the_lines_said_in_its_character_s_voice():
    links = _fill(_CALL_HEARD, _CALL_ANCHORS, _CALL_DIALOGS, _old_lady_voice())
    assert [(link.dialog_index, link.segment_indexes) for link in links] == [(1, (1, 2, 3))]
    assert 0.3 <= links[0].similarity < 0.5
    assert _fill(_CALL_HEARD, _CALL_ANCHORS, _CALL_DIALOGS) == []  # without the voices: not alike enough


def test_a_line_of_another_voice_stays_out_and_two_dialogs_are_left_to_the_search():
    links = _fill(_CALL_HEARD, _CALL_ANCHORS, _CALL_DIALOGS, _old_lady_voice((3, "Rémi")))
    assert [link.segment_indexes for link in links] == [(1, 2)]
    no_voice_heard = _fill(_CALL_HEARD, _CALL_ANCHORS, _CALL_DIALOGS, lambda _line: None)
    assert no_voice_heard == []  # none clearly hers
    two_dialogs = [*_CALL_DIALOGS[:2], ("Vieille dame", "Mon chat !"), _CALL_DIALOGS[2]]
    anchors = [GapAnchor(0, 0, 0), GapAnchor(4, 4, 3)]
    assert _fill(_CALL_HEARD, anchors, two_dialogs, _old_lady_voice()) == []


def test_a_dialog_heard_in_part_there_is_found_whole_with_its_part():
    links = _fill(_CALL_HEARD, _CALL_ANCHORS, _CALL_DIALOGS, _old_lady_voice(), part_lines={1: (1,)})
    assert [(link.dialog_index, link.segment_indexes) for link in links] == [(1, (1, 2, 3))]


_TOPICS = ("madame", "secours", "chat", "beau")


def _embed_by_topic(texts: list[str]) -> list[list[float]]:
    """A stand-in for the text model: texts naming the same thing point the same way."""
    vectors = []
    for text in texts:
        vector = [1.0 if topic in text.lower() else 0.0 for topic in _TOPICS] + [0.1]
        length = math.sqrt(sum(value * value for value in vector))
        vectors.append([value / length for value in vector])
    return vectors


_VARIATION_DIALOGS = [
    ("Rémi", "Une dame en détresse !"),
    ("Rémi", "Me voilà madame ! Je cours, je vole !"),
    ("Vieille dame", "Au secours, mon chat !"),
]
_VARIATION_HEARD = [
    "Une dame en détresse !",  # anchor
    "J'arrive madame, je fonce !",  # the same in other words
    "Il fait beau aujourd'hui.",  # unrelated
    "Au secours, mon chat !",  # anchor
]


def _meaning() -> GapMeaning:
    """Bundles of one or two lines in a row (as the alignment's), Rushes' margin and neighbours."""
    return GapMeaning(lambda first_line, _dialog: [first_line, first_line + 1], _embed_by_topic, 0.08, 10)


def test_a_bundle_saying_a_missing_dialog_in_other_words_is_a_variation():
    anchors = [GapAnchor(0, 0, 0), GapAnchor(3, 3, 2)]
    links = _fill(_VARIATION_HEARD, anchors, _VARIATION_DIALOGS, meaning=_meaning())

    assert [(link.dialog_index, link.segment_indexes, link.is_variation) for link in links] == [(1, (1,), True)]
    assert links[0].similarity < 0.5 and links[0].meaning_margin >= 0.08
    assert _fill(_VARIATION_HEARD, anchors, _VARIATION_DIALOGS) == []  # without the text model: not alike enough
