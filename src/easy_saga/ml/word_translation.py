"""Propose the English of French words with the local LLM (Qwen, the AI analysis' label model).

A proposal, not a translation the app relies on: the user checks it before adding it to their glossary (the model is
small and wrong on some words: "couloir" → stairs). Only a single word or a short phrase is kept: an answer that is a
sentence, or the word repeated, is no proposal ("").
"""

import re
from collections.abc import Callable
from typing import Protocol

_SYSTEM_MESSAGE = "You are a French-English dictionary for sound effects."
_QUESTION = 'Translate the French word "{0}" into English. Answer with the English word only.'
_LONGEST_PROPOSAL_WORDS = 3


class BriefAnswerer(Protocol):
    """A language model answering in a few words (the translation of a word)."""

    def answer_briefly(self, system_message: str, question: str, largest_token_count: int = 8) -> str:
        """The model's short answer, at most `largest_token_count` tokens."""


def propose_english_words(
    words: list[str], answerer: BriefAnswerer, on_proposed: Callable[[str, str], None]
) -> dict[str, str]:
    """Background task: a proposal for each word ("" when none), each sent as soon as it is found."""
    proposals = {}
    for word in words:
        proposals[word] = _clean_proposal(word, answerer.answer_briefly(_SYSTEM_MESSAGE, _QUESTION.format(word)))
        on_proposed(word, proposals[word])
    return proposals


def _clean_proposal(word: str, answer: str) -> str:
    proposal = re.sub(r"[^a-z' -]+", "", answer.lower()).strip(" -'")
    if not proposal or proposal == word or len(proposal.split()) > _LONGEST_PROPOSAL_WORDS:
        return ""
    return proposal
