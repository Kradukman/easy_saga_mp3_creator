"""Text folded one way for the whole core: accents, ligatures and case."""

import pytest

from easy_saga.core.common.text_folding import fold_accents, fold_text, split_words


def test_fold_accents_keeps_the_case():
    assert fold_accents("Élève à Noël") == "Eleve a Noel"


def test_ligatures_fold_like_accents_so_french_words_match():
    assert fold_accents("Cœur, sœur, Æther, Straße") == "Coeur, soeur, Aether, Strasse"


@pytest.mark.parametrize(
    ("text", "folded"), [("Œil", "oeil"), ("ÉLISE", "elise"), ("Ça VA", "ca va"), ("STRASSE", "strasse")]
)
def test_fold_text_drops_accents_ligatures_and_case(text, folded):
    assert fold_text(text) == folded


def test_words_are_split_after_folding_and_each_caller_may_keep_its_own_pattern():
    assert split_words("Aïe, l'épée ! 3 cœurs") == ["aie", "l", "epee", "3", "coeurs"]
    assert split_words("Aujourd'hui l'épée", r"[a-z']+") == ["aujourd'hui", "l'epee"]
