"""The analysis state of the episode shown in a Script tab, and the one place where it changes.

It holds the automatic analyses (rules, rules + AI), the user's corrections and decisions, whether the text
was edited, and what they give: the corrected script shown everywhere and its structure (speeches).
`to_episode` gives what the project saves. No Qt: the Script tab shows the state and calls its transitions.
"""

from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection, remove_corrections_overlapping
from easy_saga.core.episode.script.character_identity import (
    CharacterDecisions,
    reanchor_line_speakers,
    without_unused_merges,
)
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.editing.script_elements import (
    ScriptElement,
    analyze_script_elements,
    list_element_source_positions,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line_lookup import ScriptLineLookup
from easy_saga.core.episode.script.script_structure import (
    ScriptStructure,
    StructureDecisions,
    build_script_structure,
    reanchor_structure_decisions,
    remap_structure_decisions,
    with_current_line_texts,
)
from easy_saga.core.episode.script.text_format import EpisodeFormatting
from easy_saga.core.project.project_model import Episode, EpisodeSource, build_corrected_script

_TYPED_SCRIPT_EXTENSION = ".fountain"  # the analysis of typed text reads it as Fountain

LineRange = tuple[int, int, int]  # (line index, start, end) in the analysis


class EpisodeScriptState:
    """Everything the analysis of one episode depends on; `corrected_script` and `structure` follow every change."""

    def __init__(self, episode: Episode) -> None:
        self.load(episode)

    # ----- Loading and saving -------------------------------------------------

    def load(self, episode: Episode) -> None:
        """Take a saved episode as it was: nothing is analyzed again."""
        self.episode_id = episode.episode_id
        self.title = episode.title
        self.source: EpisodeSource | None = episode.source
        self.rule_based_script: AnalyzedScript = episode.rule_based_script
        self.automatic_script: AnalyzedScript = episode.automatic_script  # rules + AI (the rules' without AI)
        self.type_corrections: list[TypeCorrection] = list(episode.type_corrections)
        self.character_decisions: CharacterDecisions = episode.character_decisions
        self.structure_decisions: StructureDecisions = episode.structure_decisions
        self.is_text_edited = episode.is_text_edited  # the analysis comes from the editor
        self._rebuild()

    def to_episode(self, page_layout_key: str, export_path: str, formatting: EpisodeFormatting) -> Episode:
        """What the project saves, with what the tab's collaborators hold (layout, export, formatting)."""
        return Episode(
            episode_id=self.episode_id,
            title=self.title,
            rule_based_script=self.rule_based_script,
            automatic_script=self.automatic_script,
            type_corrections=tuple(self.type_corrections),
            character_decisions=self.character_decisions,
            structure_decisions=self.structure_decisions,
            is_text_edited=self.is_text_edited,
            source=self.source,
            page_layout_key=page_layout_key,
            export_path=export_path,
            formatting=formatting,
        )

    def get_line_lookup(self) -> ScriptLineLookup:
        """Questions about the lines of the episode's current script."""
        return ScriptLineLookup(self.corrected_script, self.structure, self.is_text_edited)

    # ----- Transitions --------------------------------------------------------

    def set_imported_script(self, analyzed_script: AnalyzedScript, source: EpisodeSource) -> None:
        """A newly imported file: the rules' analysis, nothing decided yet."""
        self.source = source
        self.rule_based_script = self.automatic_script = analyzed_script
        self.is_text_edited = False
        self.type_corrections, self.character_decisions = [], CharacterDecisions()
        self.structure_decisions = StructureDecisions()
        self._rebuild()

    def set_automatic_script(self, automatic_script: AnalyzedScript) -> None:
        """The AI's retyped analysis, or the rules' one again (AI turned off)."""
        self.automatic_script = automatic_script
        self._rebuild()

    def set_corrections(
        self,
        type_corrections: list[TypeCorrection],
        character_decisions: CharacterDecisions,
        structure_decisions: StructureDecisions | None = None,
    ) -> None:
        """The user's corrections and decisions on top of the automatic analysis (None keeps the structure ones)."""
        self.type_corrections = list(type_corrections)
        self.character_decisions = character_decisions
        if structure_decisions is not None:
            self.structure_decisions = structure_decisions
        self._rebuild()

    def set_edited_elements(self, script_elements: list[ScriptElement], renamed_line_texts: dict[int, str]) -> None:
        """The user typed: the analysis comes from the editor (types known, nothing guessed).

        `renamed_line_texts`: new texts of the lines just renamed, so the structure decisions follow them.
        """
        edited_script = analyze_script_elements(script_elements, self._get_analysis_path())
        self.structure_decisions = self._follow_structure_decisions(edited_script, renamed_line_texts)
        # A line inserted above moves the group lines' speakers below it (found again by their text).
        self.character_decisions = reanchor_line_speakers(
            self.character_decisions, self.rule_based_script.loaded_script.lines, edited_script.loaded_script.lines
        )
        # A merged name whose cues are gone is free again (typed later, it is a new character).
        self.character_decisions = without_unused_merges(self.character_decisions, edited_script.character_names)
        self.is_text_edited = True
        self.type_corrections = []  # they are in the edited text now
        self.rule_based_script = self.automatic_script = edited_script
        self._rebuild()

    # ----- Corrections asked by the user ----------------------------------------

    def with_types_changed(self, line_ranges: list[LineRange], element_type: ScriptElementType) -> list[TypeCorrection]:
        """The type corrections once these ranges get the user's type."""
        script_lines = self.automatic_script.loaded_script.lines
        return self.type_corrections + [
            TypeCorrection(line_index, start, end, element_type, script_lines[line_index].text)
            for line_index, start, end in line_ranges
        ]

    def with_types_reset(self, line_ranges: list[LineRange]) -> list[TypeCorrection]:
        """The type corrections once these ranges get their automatic type back."""
        remaining_corrections = self.type_corrections
        for line_index, start, end in line_ranges:
            remaining_corrections = remove_corrections_overlapping(remaining_corrections, line_index, start, end)
        return remaining_corrections

    # ----- Private ------------------------------------------------------------

    def _rebuild(self) -> None:
        self.corrected_script: AnalyzedScript = build_corrected_script(self.to_episode("", "", EpisodeFormatting()))
        self.structure: ScriptStructure = build_script_structure(self.corrected_script, self.structure_decisions)

    def _get_analysis_path(self) -> Path:
        """Path given to the analysis of edited text: the imported file, or the episode title."""
        if self.source is not None:
            return Path(self.source.original_path)
        return Path(self.title + _TYPED_SCRIPT_EXTENSION)

    def _follow_structure_decisions(
        self, edited_script: AnalyzedScript, renamed_line_texts: dict[int, str]
    ) -> StructureDecisions:
        """Keep the structure decisions on the same text after an edit (lines moved or split into elements)."""
        new_lines = edited_script.loaded_script.lines
        if self.is_text_edited:
            old_lines = tuple(
                replace(line, text=renamed_line_texts[line_index]) if line_index in renamed_line_texts else line
                for line_index, line in enumerate(self.rule_based_script.loaded_script.lines)
            )
            followed_decisions = reanchor_structure_decisions(self.structure_decisions, old_lines, new_lines)
            return with_current_line_texts(followed_decisions, new_lines) if renamed_line_texts else followed_decisions
        element_positions = list_element_source_positions(self.corrected_script)
        return remap_structure_decisions(self.structure_decisions, element_positions, new_lines)
