"""The words the glossary does not know yet, from file names and sound-design lines; the LLM's proposals."""

from easy_saga.core.application.sound_library.unknown_words import find_unknown_words
from easy_saga.ml.word_translation import propose_english_words


def test_unknown_words_most_frequent_first():
    texts = ["sabord_01", "sabord_02", "bidule", "pas_neige", "door_slam", "ils courent dans la cambuse", "xd3434"]
    assert find_unknown_words(texts, {}) == [("sabord", 2), ("bidule", 1), ("cambuse", 1)]


def test_the_users_glossary_and_ignored_words_are_not_unknown():
    assert find_unknown_words(["bidule", "Powel arrive"], {"bidule": "gadget"}, frozenset({"powel"})) == []


class _StubAnswerer:
    answers = {"sabord": "Porthole.", "bidule": "bidule", "cambuse": "a storeroom in the hold of the old ship"}

    def answer_briefly(self, system_message, question, largest_token_count=8):
        return next(answer for word, answer in self.answers.items() if f'"{word}"' in question)


def test_proposals_keep_short_english_answers_only():
    proposed = []
    proposals = propose_english_words(
        ["sabord", "bidule", "cambuse"], _StubAnswerer(), lambda *pair: proposed.append(pair)
    )
    assert proposals == {"sabord": "porthole", "bidule": "", "cambuse": ""}  # the word itself, a sentence: no proposal
    assert proposed == [("sabord", "porthole"), ("bidule", ""), ("cambuse", "")]
