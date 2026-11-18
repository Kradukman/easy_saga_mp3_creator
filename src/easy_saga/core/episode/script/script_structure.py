"""How the parts of a script relate: who says each speech, and what each direction applies to.

The structure is derived from the corrected analysis (types and character decisions),
then the user's structure decisions are applied on top, the same way as the type
corrections and the character decisions, so they are reversible and saved:
- a speech is always said by at least one character; it usually replies to the
  previous speech, but can be said at the same time, or be a reaction inside it;
- an indication is for the character speaking ("surprised") or for the production
  (director and actors: "after running after the bus, the character is tired");
- a sound design or music cue starts where it is written and may last over
  several dialogs, until the end of a later line chosen by the user.

Each decision stores the text of its line: if the script changed since, the
decision is dropped instead of landing on the wrong line.
"""

from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from enum import Enum

from easy_saga.core.episode.script.classified_script import AnalyzedScript, ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.line_types import is_cue_type, is_direction_type, is_indication_type
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import ScriptLine


class SpeechRelation(Enum):
    """How a speech is said compared to the previous speech."""

    REPLY = "reply"  # after the previous speech (the default)
    SIMULTANEOUS = "simultaneous"  # at the same time as the previous speech
    INTERJECTION = "interjection"  # a reaction said during the previous speech


class IndicationTarget(Enum):
    """Who an indication is written for."""

    CHARACTER = "character"  # the way the speaking character says the line: (surprised)
    PRODUCTION = "production"  # the director and the actors: what happens, the state of the scene


@dataclass(frozen=True, order=True)
class ScriptPosition:
    """A place in the script: a line and a character offset in its text."""

    line_index: int
    offset: int


@dataclass(frozen=True)
class Speech:
    """Consecutive lines said by the same character(s), from the cue to the last dialog line.

    Attributes:
        speech_index: Position of the speech in `ScriptStructure.speeches`.
        first_line_index, last_line_index: Lines of the speech (both included).
        character_names: Who says it, after the character decisions; never empty.
        relation: How it is said compared to the previous speech.
        related_speech_index: The speech it is simultaneous with or reacts to, else None.
    """

    speech_index: int
    first_line_index: int
    last_line_index: int
    character_names: tuple[str, ...]
    relation: SpeechRelation = SpeechRelation.REPLY
    related_speech_index: int | None = None


@dataclass(frozen=True)
class Direction:
    """An indication, sound design or music cue, with what it applies to.

    Attributes:
        element_type: INDICATION, SOUND_DESIGN or MUSIC.
        line_index, start, end: Where its text is (offsets in the line text).
        text: Its text.
        speech_index: The speech it is written in, None between speeches.
        target: For an indication, who it is for; None for sound design and music.
        character_names: Characters it applies to (an indication for a character), else ().
        span_start, span_end: Part of the script during which it is heard or applies.
    """

    element_type: ScriptElementType
    line_index: int
    start: int
    end: int
    text: str
    speech_index: int | None
    target: IndicationTarget | None
    character_names: tuple[str, ...]
    span_start: ScriptPosition
    span_end: ScriptPosition


@dataclass(frozen=True)
class ScriptStructure:
    """All the speeches and directions of a script, in reading order."""

    speeches: tuple[Speech, ...] = ()
    directions: tuple[Direction, ...] = ()


@dataclass(frozen=True)
class StructureDecisions:
    """The user's changes to the derived structure (immutable: each change makes a new object).

    Attributes:
        speech_relations: (first line index, its text, relation) of speeches not simply replying.
        indication_targets: (line index, its text, segment start, target) of indications retargeted.
        direction_spans: (line index, its text, segment start, end line index, end line text)
            of sound design and music cues lasting until the end of a later line.
    """

    speech_relations: tuple[tuple[int, str, SpeechRelation], ...] = ()
    indication_targets: tuple[tuple[int, str, int, IndicationTarget], ...] = ()
    direction_spans: tuple[tuple[int, str, int, int, str], ...] = ()

    def with_speech_relation(
        self, first_line_index: int, line_text: str, relation: SpeechRelation
    ) -> "StructureDecisions":
        """Say how the speech starting at this line relates to the previous one (REPLY removes the decision)."""
        kept_relations = tuple(decision for decision in self.speech_relations if decision[0] != first_line_index)
        if relation == SpeechRelation.REPLY:
            return replace(self, speech_relations=kept_relations)
        return replace(self, speech_relations=kept_relations + ((first_line_index, line_text, relation),))

    def with_indication_target(
        self, line_index: int, line_text: str, start: int, target: IndicationTarget
    ) -> "StructureDecisions":
        """Choose who the indication at this place is for."""
        kept_targets = tuple(
            decision for decision in self.indication_targets if (decision[0], decision[2]) != (line_index, start)
        )
        return replace(self, indication_targets=kept_targets + ((line_index, line_text, start, target),))

    def with_direction_span(
        self, line_index: int, line_text: str, start: int, end_line_index: int | None, end_line_text: str = ""
    ) -> "StructureDecisions":
        """Make the cue at this place last until the end of `end_line_index` (None: back to its own place)."""
        kept_spans = tuple(
            decision for decision in self.direction_spans if (decision[0], decision[2]) != (line_index, start)
        )
        if end_line_index is None or end_line_index <= line_index:
            return replace(self, direction_spans=kept_spans)
        return replace(
            self, direction_spans=kept_spans + ((line_index, line_text, start, end_line_index, end_line_text),)
        )


def build_script_structure(analyzed_script: AnalyzedScript, decisions: StructureDecisions) -> ScriptStructure:
    """Speeches and directions of a corrected analysis, with the user's structure decisions applied.

    Args:
        analyzed_script: The analysis with the type corrections and character decisions applied
            (`ClassifiedLine.speaker_names` tells who really speaks).
        decisions: The user's structure decisions.
    """
    script_lines = analyzed_script.loaded_script.lines
    current_decisions = _without_stale_decisions(decisions, script_lines)
    speeches = _apply_speech_relations(_list_speeches(analyzed_script.classified_lines), current_decisions)
    speech_index_by_line = {
        line_index: speech.speech_index
        for speech in speeches
        for line_index in range(speech.first_line_index, speech.last_line_index + 1)
    }
    directions = []
    for classified_line in analyzed_script.classified_lines:
        for segment in classified_line.segments:
            if is_direction_type(segment.element_type):
                speech_index = speech_index_by_line.get(classified_line.line_index)
                direction = _build_direction(classified_line, segment, script_lines, speeches, speech_index)
                directions.append(_apply_direction_decisions(direction, current_decisions, script_lines))
    return ScriptStructure(speeches=tuple(speeches), directions=tuple(directions))


def find_speech_at_line(structure: ScriptStructure, line_index: int) -> Speech | None:
    """The speech containing this line, None between speeches."""
    for speech in structure.speeches:
        if speech.first_line_index <= line_index <= speech.last_line_index:
            return speech
    return None


def list_directions_during(structure: ScriptStructure, speech: Speech) -> list[Direction]:
    """Directions applying while this speech is said (written in it, or a cue lasting over it)."""
    speech_start = ScriptPosition(speech.first_line_index, 0)
    speech_end = ScriptPosition(speech.last_line_index + 1, 0)
    return [
        direction
        for direction in structure.directions
        if direction.span_start < speech_end and speech_start <= direction.span_end
    ]


def remap_structure_decisions(
    decisions: StructureDecisions, element_positions: list[tuple[int, int]], element_lines: tuple[ScriptLine, ...]
) -> StructureDecisions:
    """Move the decisions made on an imported script to the editor lines, when its text is first edited.

    In the editor, each element is a line of its own ("NELI -- Oh non" becomes "NELI" and
    "Oh non"), so a decision moves to the element holding its place.

    Args:
        decisions: Decisions on the imported script's lines.
        element_positions: For each element, its source line and the start of its text there
            (`list_element_source_positions`).
        element_lines: The lines of the edited script, one per element.
    """
    if len(element_positions) != len(element_lines):
        return StructureDecisions()

    speech_relations = []
    for line_index, _line_text, relation in decisions.speech_relations:
        element_index = _find_element_index(element_positions, line_index, 0)
        if element_index is not None:
            speech_relations.append((element_index, element_lines[element_index].text, relation))
    indication_targets = []
    for line_index, _line_text, start, target in decisions.indication_targets:
        element_index = _find_element_index(element_positions, line_index, start)
        if element_index is not None:
            new_start = _get_element_start(element_positions, element_index, start)
            indication_targets.append((element_index, element_lines[element_index].text, new_start, target))
    direction_spans = []
    for line_index, _line_text, start, end_line_index, _end_line_text in decisions.direction_spans:
        element_index = _find_element_index(element_positions, line_index, start)
        end_element_index = _find_last_element_index(element_positions, end_line_index)
        if element_index is not None and end_element_index is not None and end_element_index > element_index:
            new_start = _get_element_start(element_positions, element_index, start)
            end_text = element_lines[end_element_index].text
            direction_spans.append(
                (element_index, element_lines[element_index].text, new_start, end_element_index, end_text)
            )
    return StructureDecisions(tuple(speech_relations), tuple(indication_targets), tuple(direction_spans))


def _find_element_index(element_positions: list[tuple[int, int]], line_index: int, offset: int) -> int | None:
    """The element of a source line holding this offset (the line's first element before any start)."""
    line_element_indexes = [index for index, position in enumerate(element_positions) if position[0] == line_index]
    started_indexes = [index for index in line_element_indexes if element_positions[index][1] <= offset]
    if started_indexes:
        return started_indexes[-1]
    return line_element_indexes[0] if line_element_indexes else None


def _find_last_element_index(element_positions: list[tuple[int, int]], line_index: int) -> int | None:
    line_element_indexes = [index for index, position in enumerate(element_positions) if position[0] == line_index]
    return line_element_indexes[-1] if line_element_indexes else None


def _get_element_start(element_positions: list[tuple[int, int]], element_index: int, offset: int) -> int:
    return max(offset - element_positions[element_index][1], 0)


def reanchor_structure_decisions(
    decisions: StructureDecisions, old_lines: tuple[ScriptLine, ...], new_lines: tuple[ScriptLine, ...]
) -> StructureDecisions:
    """Follow the lines after an edit: a line inserted above moves the decisions below it.

    Unchanged lines are matched by their text; decisions on changed or removed lines are dropped.
    """
    new_index_by_old_index = _match_unchanged_lines(old_lines, new_lines)
    speech_relations = tuple(
        (new_index_by_old_index[line_index], line_text, relation)
        for line_index, line_text, relation in decisions.speech_relations
        if line_index in new_index_by_old_index
    )
    indication_targets = tuple(
        (new_index_by_old_index[line_index], line_text, start, target)
        for line_index, line_text, start, target in decisions.indication_targets
        if line_index in new_index_by_old_index
    )
    direction_spans = tuple(
        (new_index_by_old_index[line_index], line_text, start, new_index_by_old_index[end_line_index], end_line_text)
        for line_index, line_text, start, end_line_index, end_line_text in decisions.direction_spans
        if line_index in new_index_by_old_index and end_line_index in new_index_by_old_index
    )
    return StructureDecisions(speech_relations, indication_targets, direction_spans)


def with_current_line_texts(decisions: StructureDecisions, lines: tuple[ScriptLine, ...]) -> StructureDecisions:
    """The same decisions, their stored line texts taken from `lines` (after lines were renamed in place)."""

    def get_text(line_index: int, stored_text: str) -> str:
        return lines[line_index].text if 0 <= line_index < len(lines) else stored_text

    return StructureDecisions(
        tuple(
            (line_index, get_text(line_index, line_text), relation)
            for line_index, line_text, relation in decisions.speech_relations
        ),
        tuple(
            (line_index, get_text(line_index, line_text), start, target)
            for line_index, line_text, start, target in decisions.indication_targets
        ),
        tuple(
            (
                line_index,
                get_text(line_index, line_text),
                start,
                end_line_index,
                get_text(end_line_index, end_line_text),
            )
            for line_index, line_text, start, end_line_index, end_line_text in decisions.direction_spans
        ),
    )


def structure_decisions_to_json(decisions: StructureDecisions) -> dict:
    """Convert the decisions to a JSON-ready dictionary."""
    return {
        "speech_relations": [
            [line_index, line_text, relation.value] for line_index, line_text, relation in decisions.speech_relations
        ],
        "indication_targets": [
            [line_index, line_text, start, target.value]
            for line_index, line_text, start, target in decisions.indication_targets
        ],
        "direction_spans": [list(direction_span) for direction_span in decisions.direction_spans],
    }


def structure_decisions_from_json(json_decisions: object, lines: tuple[ScriptLine, ...]) -> StructureDecisions:
    """Rebuild saved decisions; malformed ones give no decision, stale ones are dropped."""
    if not isinstance(json_decisions, dict):
        return StructureDecisions()
    try:
        decisions = StructureDecisions(
            speech_relations=tuple(
                (int(line_index), str(line_text), SpeechRelation(relation))
                for line_index, line_text, relation in json_decisions.get("speech_relations", [])
            ),
            indication_targets=tuple(
                (int(line_index), str(line_text), int(start), IndicationTarget(target))
                for line_index, line_text, start, target in json_decisions.get("indication_targets", [])
            ),
            direction_spans=tuple(
                (int(line_index), str(line_text), int(start), int(end_line_index), str(end_line_text))
                for line_index, line_text, start, end_line_index, end_line_text in json_decisions.get(
                    "direction_spans", []
                )
            ),
        )
    except (TypeError, ValueError):
        return StructureDecisions()
    return _without_stale_decisions(decisions, lines)


# ----- Speeches -----------------------------------------------------------------


def _list_speeches(classified_lines: tuple[ClassifiedLine, ...]) -> list[Speech]:
    """Group the spoken lines: a cue line, or a change of speaker, starts a new speech."""
    speeches: list[Speech] = []
    previous_speaker_name = ""
    for classified_line in classified_lines:
        if not classified_line.speaker_name:
            previous_speaker_name = ""
            continue
        is_cue_line = any(is_cue_type(segment.element_type) for segment in classified_line.segments)
        if is_cue_line or classified_line.speaker_name != previous_speaker_name:
            character_names = classified_line.speaker_names or (classified_line.speaker_name,)
            line_index = classified_line.line_index
            speeches.append(Speech(len(speeches), line_index, line_index, character_names))
        else:
            speeches[-1] = replace(speeches[-1], last_line_index=classified_line.line_index)
        previous_speaker_name = classified_line.speaker_name
    return speeches


def _apply_speech_relations(speeches: list[Speech], decisions: StructureDecisions) -> list[Speech]:
    """Mark the speeches the user said are simultaneous with, or a reaction inside, the previous one."""
    relation_by_first_line = {line_index: relation for line_index, _line_text, relation in decisions.speech_relations}
    related_speeches = []
    for speech in speeches:
        relation = relation_by_first_line.get(speech.first_line_index)
        if relation is None or speech.speech_index == 0:
            related_speeches.append(speech)
        else:
            related_speeches.append(replace(speech, relation=relation, related_speech_index=speech.speech_index - 1))
    return related_speeches


# ----- Directions ---------------------------------------------------------------


def _build_direction(
    classified_line: ClassifiedLine,
    segment: ClassifiedSegment,
    script_lines: tuple[ScriptLine, ...],
    speeches: list[Speech],
    speech_index: int | None,
) -> Direction:
    """A direction with its default target: the speaking character inside a speech, else the production."""
    line_index = classified_line.line_index
    is_indication = is_indication_type(segment.element_type)
    is_in_speech = speech_index is not None
    target = None
    if is_indication:
        target = IndicationTarget.CHARACTER if is_in_speech else IndicationTarget.PRODUCTION
    character_names = speeches[speech_index].character_names if is_in_speech and is_indication else ()
    return Direction(
        element_type=segment.element_type,
        line_index=line_index,
        start=segment.start,
        end=segment.end,
        text=script_lines[line_index].text[segment.start : segment.end],
        speech_index=speech_index,
        target=target,
        character_names=character_names,
        span_start=ScriptPosition(line_index, segment.start),
        span_end=ScriptPosition(line_index, segment.end),
    )


def _apply_direction_decisions(
    direction: Direction, decisions: StructureDecisions, script_lines: tuple[ScriptLine, ...]
) -> Direction:
    """The user's target for an indication, the user's span for a sound design or music cue."""
    direction_key = (direction.line_index, direction.start)
    if is_indication_type(direction.element_type):
        for line_index, _line_text, start, target in decisions.indication_targets:
            if (line_index, start) == direction_key:
                character_names = direction.character_names if target == IndicationTarget.CHARACTER else ()
                return replace(direction, target=target, character_names=character_names)
        return direction
    for line_index, _line_text, start, end_line_index, _end_line_text in decisions.direction_spans:
        if (line_index, start) == direction_key:
            span_end = ScriptPosition(end_line_index, len(script_lines[end_line_index].text))
            return replace(direction, span_end=span_end)
    return direction


def _match_unchanged_lines(old_lines: tuple[ScriptLine, ...], new_lines: tuple[ScriptLine, ...]) -> dict[int, int]:
    """Old line index -> new line index, for the lines whose text did not change."""
    line_matcher = SequenceMatcher(
        None,
        [script_line.text for script_line in old_lines],
        [script_line.text for script_line in new_lines],
        autojunk=False,
    )
    new_index_by_old_index = {}
    for old_start, new_start, block_size in line_matcher.get_matching_blocks():
        for block_offset in range(block_size):
            new_index_by_old_index[old_start + block_offset] = new_start + block_offset
    return new_index_by_old_index


def _without_stale_decisions(decisions: StructureDecisions, lines: tuple[ScriptLine, ...]) -> StructureDecisions:
    """Drop the decisions whose line (or end line) no longer has the saved text."""

    def is_line_unchanged(line_index: int, line_text: str) -> bool:
        return 0 <= line_index < len(lines) and lines[line_index].text == line_text

    return StructureDecisions(
        speech_relations=tuple(decision for decision in decisions.speech_relations if is_line_unchanged(*decision[:2])),
        indication_targets=tuple(
            decision for decision in decisions.indication_targets if is_line_unchanged(*decision[:2])
        ),
        direction_spans=tuple(
            decision
            for decision in decisions.direction_spans
            if is_line_unchanged(*decision[:2]) and is_line_unchanged(decision[3], decision[4])
        ),
    )
