"""The gaps between two dialogs linked in order: the lines left there, grouped in every way, are the dialogs missing."""

from dataclasses import replace

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.gap_filling import GapAnchor, GapScript, fill_gaps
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


def _fill(heard_lines, anchors, dialogs=_DIALOGS, line_voice=None, rules=None):
    rules = rules or get_configuration().finish.alignment
    used = {anchor_line for anchor in anchors for anchor_line in range(anchor.first_segment, anchor.last_segment + 1)}
    used_dialogs = {anchor.dialog_index for anchor in anchors}
    return fill_gaps(_script(heard_lines, dialogs), anchors, used, used_dialogs, rules, line_voice)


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
