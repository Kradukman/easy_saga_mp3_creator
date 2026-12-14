"""Right-click actions on the structure of the script, shared by the script view and the editor.

- on a speech: it replies to the previous one, is said at the same time, or is a reaction during it;
- on an indication: it is for the character speaking, or for the production (director, actors);
- on a sound design or music cue: it lasts until the end of one of the next speeches.
The menu only builds the new decisions; the Script tab applies them (with undo).
"""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.script.line_types import get_line_type
from easy_saga.core.episode.script.script_line import ScriptLine
from easy_saga.core.episode.script.script_structure import (
    Direction,
    IndicationTarget,
    ScriptStructure,
    Speech,
    SpeechRelation,
    StructureDecisions,
    find_speech_at_line,
)

# Speeches proposed as the end of a sound design or music cue.
_MAX_PROPOSED_SPAN_ENDS = 12
_SPEECH_LABEL_LENGTH = 40

StructureDecisionsCallback = Callable[[StructureDecisions], None]


def add_structure_actions(
    menu: QMenu,
    structure: ScriptStructure,
    decisions: StructureDecisions,
    script_lines: tuple[ScriptLine, ...],
    line_index: int,
    position_in_line: int,
    on_decisions_chosen: StructureDecisionsCallback,
) -> None:
    """Add the submenus that apply to this place of the script (nothing when none applies)."""
    speech = find_speech_at_line(structure, line_index)
    direction = _find_direction_at(structure, line_index, position_in_line)
    if speech is None and direction is None:
        return
    menu.addSeparator()
    if speech is not None and speech.speech_index > 0:
        menu.addMenu(_build_speech_relation_menu(menu, speech, decisions, script_lines, on_decisions_chosen))
    if direction is not None and get_line_type(direction.element_type).is_indication:
        menu.addMenu(_build_indication_target_menu(menu, direction, decisions, script_lines, on_decisions_chosen))
    if direction is not None and get_line_type(direction.element_type).spans_lines:
        menu.addMenu(_build_span_menu(menu, direction, structure, decisions, script_lines, on_decisions_chosen))


def _find_direction_at(structure: ScriptStructure, line_index: int, position_in_line: int) -> Direction | None:
    """The direction under the cursor, or the only direction of the line."""
    line_directions = [direction for direction in structure.directions if direction.line_index == line_index]
    for direction in line_directions:
        if direction.start <= position_in_line <= direction.end:
            return direction
    return line_directions[0] if len(line_directions) == 1 else None


def _build_speech_relation_menu(
    parent_menu: QMenu,
    speech: Speech,
    decisions: StructureDecisions,
    script_lines: tuple[ScriptLine, ...],
    on_decisions_chosen: StructureDecisionsCallback,
) -> QMenu:
    relation_names = {
        SpeechRelation.REPLY: QCoreApplication.translate("ScriptStructureMenu", "Replies to the previous speech"),
        SpeechRelation.SIMULTANEOUS: QCoreApplication.translate(
            "ScriptStructureMenu", "Said at the same time as the previous speech"
        ),
        SpeechRelation.INTERJECTION: QCoreApplication.translate(
            "ScriptStructureMenu", "Reaction during the previous speech"
        ),
    }
    relation_menu = QMenu(
        QCoreApplication.translate("ScriptStructureMenu", "Speech of {0}").format(" + ".join(speech.character_names)),
        parent_menu,
    )
    first_line_text = script_lines[speech.first_line_index].text
    for relation, relation_name in relation_names.items():
        relation_action = relation_menu.addAction(relation_name)
        relation_action.setCheckable(True)
        relation_action.setChecked(relation == speech.relation)
        new_decisions = decisions.with_speech_relation(speech.first_line_index, first_line_text, relation)
        relation_action.triggered.connect(lambda _checked, chosen=new_decisions: on_decisions_chosen(chosen))
    return relation_menu


def _build_indication_target_menu(
    parent_menu: QMenu,
    direction: Direction,
    decisions: StructureDecisions,
    script_lines: tuple[ScriptLine, ...],
    on_decisions_chosen: StructureDecisionsCallback,
) -> QMenu:
    target_menu = QMenu(QCoreApplication.translate("ScriptStructureMenu", "Indication for"), parent_menu)
    line_text = script_lines[direction.line_index].text
    target_names = {
        IndicationTarget.CHARACTER: QCoreApplication.translate("ScriptStructureMenu", "The character speaking"),
        IndicationTarget.PRODUCTION: QCoreApplication.translate(
            "ScriptStructureMenu", "The production (director, actors)"
        ),
    }
    for target, target_name in target_names.items():
        target_action = target_menu.addAction(target_name)
        target_action.setCheckable(True)
        target_action.setChecked(target == direction.target)
        # Between speeches, nobody is speaking: the indication can only be for the production.
        target_action.setEnabled(target == IndicationTarget.PRODUCTION or direction.speech_index is not None)
        new_decisions = decisions.with_indication_target(direction.line_index, line_text, direction.start, target)
        target_action.triggered.connect(lambda _checked, chosen=new_decisions: on_decisions_chosen(chosen))
    return target_menu


def _build_span_menu(
    parent_menu: QMenu,
    direction: Direction,
    structure: ScriptStructure,
    decisions: StructureDecisions,
    script_lines: tuple[ScriptLine, ...],
    on_decisions_chosen: StructureDecisionsCallback,
) -> QMenu:
    """ "Only here", then the next speeches: the cue lasts until the end of the chosen one."""
    span_menu = QMenu(QCoreApplication.translate("ScriptStructureMenu", "Lasts until"), parent_menu)
    line_text = script_lines[direction.line_index].text
    only_here_action = span_menu.addAction(QCoreApplication.translate("ScriptStructureMenu", "Only here"))
    only_here_action.setCheckable(True)
    only_here_action.setChecked(direction.span_end.line_index == direction.line_index)
    only_here_decisions = decisions.with_direction_span(direction.line_index, line_text, direction.start, None)
    only_here_action.triggered.connect(lambda _checked: on_decisions_chosen(only_here_decisions))
    next_speeches = [speech for speech in structure.speeches if speech.last_line_index > direction.line_index]
    for speech in next_speeches[:_MAX_PROPOSED_SPAN_ENDS]:
        end_line_text = script_lines[speech.last_line_index].text
        speech_label = f"{' + '.join(speech.character_names)}: {end_line_text[:_SPEECH_LABEL_LENGTH]}"
        end_action = span_menu.addAction(
            QCoreApplication.translate("ScriptStructureMenu", "End of {0}").format(speech_label)
        )
        end_action.setCheckable(True)
        end_action.setChecked(direction.span_end.line_index == speech.last_line_index)
        new_decisions = decisions.with_direction_span(
            direction.line_index, line_text, direction.start, speech.last_line_index, end_line_text
        )
        end_action.triggered.connect(lambda _checked, chosen=new_decisions: on_decisions_chosen(chosen))
    return span_menu
