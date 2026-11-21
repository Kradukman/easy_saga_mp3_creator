"""Voices of a rush that may be one person (the grouping split an actor in two): Same voice merges them, Different
keeps them apart. The rows, the keyboard and the focus come from `PairSuggestionsPanel`, as for similar names.
"""

import html

from PySide6.QtCore import Signal

from easy_saga.core.episode.rushes.voice_merging import SimilarVoicePair, VoiceSimilarityVerdict
from easy_saga.ui.common.pair_suggestions_panel import PairSuggestion, PairSuggestionsPanel, PairTexts

_LISTED_CHARACTERS = 3  # characters named in a reason


class SimilarVoicesPanel(PairSuggestionsPanel):
    """One row per pair of voices: their clips, the verdict and why, the kept voice, Same voice / Different."""

    voices_merge_requested = Signal(int, int)  # (merged voice, kept voice)
    voices_said_different = Signal(int, int)

    def __init__(self) -> None:
        super().__init__()
        self.same_requested.connect(lambda merged, kept: self.voices_merge_requested.emit(merged, kept))
        self.different_requested.connect(lambda first, second: self.voices_said_different.emit(first, second))

    def get_texts(self) -> PairTexts:
        return PairTexts(
            keep_label=self.tr("Keep:"),
            same_button=self.tr("Same voice"),
            same_button_tooltip=self.tr("One person: the clips of both go to the kept voice (Return also answers)"),
            different_button=self.tr("Different"),
            nothing_to_review=self.tr("Nothing to review"),
        )

    def describe_pair(self, voice_pair: SimilarVoicePair) -> PairSuggestion:
        first_name = self.tr("Voice {0}").format(voice_pair.first_voice)
        second_name = self.tr("Voice {0}").format(voice_pair.second_voice)
        description_html = (
            f"<b>{first_name}</b> ({self._describe_clips(voice_pair.first_clip_count)}) · "
            f"<b>{second_name}</b> ({self._describe_clips(voice_pair.second_clip_count)}) — "
            f"<i>{self._describe_verdict(voice_pair)}</i><br><small>{html.escape(self._describe_reason(voice_pair))}</small>"
        )
        return PairSuggestion(
            voice_pair.first_voice, voice_pair.second_voice, first_name, second_name, description_html
        )

    def _describe_clips(self, clip_count: int) -> str:
        return self.tr("1 clip") if clip_count == 1 else self.tr("{0} clips").format(clip_count)

    def _describe_verdict(self, voice_pair: SimilarVoicePair) -> str:
        verdict_texts = {
            VoiceSimilarityVerdict.SAME_ACTOR: self.tr("probably the same actor"),
            VoiceSimilarityVerdict.UNSURE: self.tr("not sure"),
            VoiceSimilarityVerdict.TWO_PEOPLE: self.tr("probably two people"),
        }
        return verdict_texts[voice_pair.verdict]

    def _describe_reason(self, voice_pair: SimilarVoicePair) -> str:
        """Why: the characters they both play, or that they play different ones, or that one's are not known."""
        for voice, speakers in (
            (voice_pair.first_voice, voice_pair.first_speakers),
            (voice_pair.second_voice, voice_pair.second_speakers),
        ):
            if not speakers:
                return self.tr("The characters of voice {0} are not known (set aside, or not linked yet).").format(
                    voice
                )
        shared_speakers = voice_pair.list_shared_speakers()
        if voice_pair.verdict == VoiceSimilarityVerdict.SAME_ACTOR or shared_speakers:
            return self.tr("Both play {0}.").format(", ".join(shared_speakers[:_LISTED_CHARACTERS]))
        return self.tr("They play different characters (voice {0}: {1}; voice {2}: {3}).").format(
            voice_pair.first_voice,
            self._list_names(voice_pair.first_speakers),
            voice_pair.second_voice,
            self._list_names(voice_pair.second_speakers),
        )

    def _list_names(self, speakers: tuple[tuple[str, int], ...]) -> str:
        names = ", ".join(speaker for speaker, _take_count in speakers[:_LISTED_CHARACTERS])
        return names + ("…" if len(speakers) > _LISTED_CHARACTERS else "")
