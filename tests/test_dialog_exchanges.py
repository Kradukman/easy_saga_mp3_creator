"""Exchanges: the lines left that are parts of the dialogs near them, each character saying their lines in order."""

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.dialog_exchanges import ExchangeAnchor, find_exchange_parts
from easy_saga.core.episode.rushes.dialog_matching import normalize_words

_DIALOGS = [
    ("Vieille dame", "AU SECOURS !"),
    ("Rémi", "OH ! Une dame en détresse ! Léo, ce n’est que partie remise."),
    ("Vieille dame", "AU SECOURS ! QUELQU’UN ! À L’AIDE !"),
]
_HEARD = [
    "Au secours!",  # said once more, far away, before the dialog linked below
    "Au secours!",  # linked: dialog 0
    "Oh! Une dame en détresse! Léo, ce n'est que partie remise.",  # linked: dialog 1
    "Au secours!",  # the start of dialog 2
]
_ANCHORS = [ExchangeAnchor(1, 1, 0, 0, (0, 1)), ExchangeAnchor(2, 2, 1, 1, (0, 10))]


def _find_parts(dialog_speakers=()) -> list[tuple[int, int]]:
    parts = find_exchange_parts(
        [normalize_words(text) for text in _HEARD],
        [normalize_words(text) for _speaker, text in _DIALOGS],
        _ANCHORS,
        get_configuration().finish.alignment,
        dialog_speakers=dialog_speakers,
    )
    return [(part.segment_index, part.dialog_index) for part in parts]


def test_a_character_never_says_a_later_line_before_an_earlier_one():
    assert _find_parts() == [(0, 2)]  # without the speakers: the first call heard is taken for the later dialog
    assert _find_parts([speaker for speaker, _text in _DIALOGS]) == [(3, 2)]  # Vieille dame's order kept
