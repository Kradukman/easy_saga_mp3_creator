from pathlib import Path

import pytest
from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_structure import (
    IndicationTarget,
    SpeechRelation,
    StructureDecisions,
    build_script_structure,
)
from easy_saga.ui.episode.script.script_structure_menu import add_structure_actions

# Lines: 0 scene, 2 sound design, 4-5 JOE, 7 indication between speeches, 9-10 NELI, 12-13 JOE.
_SCRIPT_TEXT = (
    "INT. HANGAR - NUIT\n\nSFX: Une alarme hurle.\n\nJOE\nOn part !\n\nIls courent.\n\n"
    "NELI\nAttends-moi !\n\nJOE\nVite !\n"
)


@pytest.fixture
def analyzed_script(tmp_path: Path):
    script_path = tmp_path / "episode.fountain"
    script_path.write_text(_SCRIPT_TEXT, encoding="utf-8")
    return analyze_script(script_path)


def _open_menu(qtbot, analyzed_script, line_index: int, decisions=StructureDecisions()):
    """The right-click menu at the start of this line, and the decisions its actions ask for."""
    chosen_decisions = []
    menu = QMenu()
    add_structure_actions(
        menu,
        build_script_structure(analyzed_script, decisions),
        decisions,
        analyzed_script.loaded_script.lines,
        line_index,
        0,
        chosen_decisions.append,
    )
    return menu, chosen_decisions


def _list_submenus(menu: QMenu) -> dict[str, QMenu]:
    return {action.text(): action.menu() for action in menu.actions() if action.menu() is not None}


def _find_action(submenu: QMenu, text_start: str):
    return next(action for action in submenu.actions() if action.text().startswith(text_start))


def test_nothing_is_added_outside_speeches_and_directions(qtbot, analyzed_script):
    menu, _chosen = _open_menu(qtbot, analyzed_script, 0)  # the scene heading

    assert menu.actions() == []


def test_the_first_speech_has_no_relation_to_choose(qtbot, analyzed_script):
    menu, _chosen = _open_menu(qtbot, analyzed_script, 4)

    assert _list_submenus(menu) == {}


def test_a_speech_relation_is_checked_and_can_be_changed(qtbot, analyzed_script):
    menu, chosen_decisions = _open_menu(qtbot, analyzed_script, 10)  # in NELI's speech
    relation_menu = _list_submenus(menu)["Speech of NELI"]

    assert _find_action(relation_menu, "Replies").isChecked()
    _find_action(relation_menu, "Reaction during").trigger()

    assert chosen_decisions[0].speech_relations == ((9, "NELI", SpeechRelation.INTERJECTION),)


def test_an_indication_between_speeches_can_only_be_for_the_production(qtbot, analyzed_script):
    menu, chosen_decisions = _open_menu(qtbot, analyzed_script, 7)
    target_menu = _list_submenus(menu)["Indication for"]

    assert not _find_action(target_menu, "The character speaking").isEnabled()
    assert _find_action(target_menu, "The production").isChecked()
    _find_action(target_menu, "The production").trigger()
    assert chosen_decisions[0].indication_targets == ((7, "Ils courent.", 0, IndicationTarget.PRODUCTION),)


def test_a_sound_cue_can_last_until_the_end_of_a_next_speech(qtbot, analyzed_script):
    menu, chosen_decisions = _open_menu(qtbot, analyzed_script, 2)
    span_menu = _list_submenus(menu)["Lasts until"]

    assert [action.text() for action in span_menu.actions()] == [
        "Only here",
        "End of JOE: On part !",
        "End of NELI: Attends-moi !",
        "End of JOE: Vite !",
    ]
    assert _find_action(span_menu, "Only here").isChecked()
    _find_action(span_menu, "End of NELI").trigger()

    assert chosen_decisions[0].direction_spans == ((2, "Une alarme hurle.", 0, 10, "Attends-moi !"),)


def test_a_chosen_span_is_checked_and_only_here_gives_it_up(qtbot, analyzed_script):
    spanning_decisions = StructureDecisions().with_direction_span(2, "Une alarme hurle.", 0, 10, "Attends-moi !")
    menu, chosen_decisions = _open_menu(qtbot, analyzed_script, 2, spanning_decisions)
    span_menu = _list_submenus(menu)["Lasts until"]

    assert _find_action(span_menu, "End of NELI").isChecked()
    _find_action(span_menu, "Only here").trigger()

    assert chosen_decisions[0].direction_spans == ()
