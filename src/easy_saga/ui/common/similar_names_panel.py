"""Similar character names: ask the user whether it is a typo (same character) or two characters.

Used in an episode's Characters view and in the project's Characters tab. The rows, the keyboard (Up / Down,
Return answers "Same character") and the focus after an answer come from `PairSuggestionsPanel`, shared with the
similar voices of a rush.
"""

from PySide6.QtCore import Signal

from easy_saga.core.episode.script.character_suggestions import NameSimilarityVerdict, SimilarNamePair
from easy_saga.ui.common.pair_suggestions_panel import PairSuggestion, PairSuggestionsPanel, PairTexts


class SimilarNamesPanel(PairSuggestionsPanel):
    """One row per similar pair: names, hint, kept name, Same character / Different."""

    merge_requested = Signal(str, str)  # variant name, kept name
    pair_dismissed = Signal(str, str)  # the two names are different characters

    def __init__(self) -> None:
        super().__init__()
        self.same_requested.connect(lambda variant_name, kept_name: self.merge_requested.emit(variant_name, kept_name))
        self.different_requested.connect(
            lambda first_name, second_name: self.pair_dismissed.emit(first_name, second_name)
        )

    def set_similar_pairs(self, similar_pairs: list[SimilarNamePair]) -> None:
        """Show these pairs (replacing the previous ones)."""
        self.set_pairs(similar_pairs)

    def get_similar_pairs(self) -> list[SimilarNamePair]:
        """The pairs shown, in order."""
        return list(self._pairs)

    def get_texts(self) -> PairTexts:
        return PairTexts(
            keep_label=self.tr("Keep name:"),
            same_button=self.tr("Same character"),
            same_button_tooltip=self.tr("Return on a suggestion also answers Same character"),
            different_button=self.tr("Different"),
            nothing_to_review=self.tr("Nothing to review"),
        )

    def describe_pair(self, similar_pair: SimilarNamePair) -> PairSuggestion:
        """Names with their line counts, the verdict and why."""
        return PairSuggestion(
            first_key=similar_pair.first_name,
            second_key=similar_pair.second_name,
            first_label=similar_pair.first_name,
            second_label=similar_pair.second_name,
            description_html=(
                f"<b>{similar_pair.first_name}</b> ({similar_pair.first_line_count}) · "
                f"<b>{similar_pair.second_name}</b> ({similar_pair.second_line_count}) — "
                f"<i>{self._describe_verdict(similar_pair)}</i><br><small>{self._describe_reason(similar_pair)}</small>"
            ),
        )

    def _describe_verdict(self, similar_pair: SimilarNamePair) -> str:
        if similar_pair.verdict == NameSimilarityVerdict.KNOWN_ELSEWHERE:
            if similar_pair.known_from_episode:
                return self.tr("same character in {0}").format(similar_pair.known_from_episode)
            return self.tr("already the same character in the project")
        verdict_texts = {
            NameSimilarityVerdict.TYPO: self.tr("probably a typo"),
            NameSimilarityVerdict.UNSURE: self.tr("not sure"),
            NameSimilarityVerdict.TWO_CHARACTERS: self.tr("probably two characters"),
        }
        return verdict_texts[similar_pair.verdict]

    def _describe_reason(self, similar_pair: SimilarNamePair) -> str:
        """Why: where the other name comes from, and a character doesn't answer themselves."""
        if similar_pair.verdict == NameSimilarityVerdict.KNOWN_ELSEWHERE:
            return self.tr("Merged before: one click (or Return) does it here too.")
        if similar_pair.direct_reply_count:
            return self.tr("They reply to each other {0} times.").format(similar_pair.direct_reply_count)
        if similar_pair.known_from_episode:
            return self.tr("They never reply to each other (the rarer name speaks in {0}).").format(
                similar_pair.known_from_episode
            )
        return self.tr("They never reply to each other.")
