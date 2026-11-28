"""The Sound design feature tab: Scene ▸ Ambiance ▸ sounds, search, the chosen sound, its line in the script."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.ui.episode.sound_design.sound_design_tab import SoundDesignTab
from sound_cues_fixtures import SCRIPT_TEXT


def _analyze(tmp_path: Path, text: str):
    script_path = tmp_path / "episode.txt"
    script_path.write_text(text, encoding="utf-8")
    return analyze_script(script_path)


def _build_tab(qtbot, tmp_path: Path) -> SoundDesignTab:
    tab = SoundDesignTab()
    qtbot.addWidget(tab)
    tab.set_script(_analyze(tmp_path, SCRIPT_TEXT))
    tab.show()
    return tab


def test_the_tree_shows_scenes_ambiances_and_sounds(qtbot, tmp_path):
    tab = _build_tab(qtbot, tmp_path)
    assert tab.cue_tree.list_shown_texts() == [
        "Before the first scene",
        "No ambiance",
        "[Bruitage de porte]",
        "SEQUENCE 01",
        "No ambiance",
        "[Bruitage de klaxon]",
        "Ambiance taverne",
        "(coup de marteau)",
        "[Bruitage de verre cassé]",
        "Ambiance gare",
        "SEQUENCE 02",
        "No ambiance",
        "[Bruitage de pas]",
    ]


def test_search_keeps_the_scene_and_ambiance_of_a_matching_sound(qtbot, tmp_path):
    tab = _build_tab(qtbot, tmp_path)
    tab.cue_tree.search_field.setText("marteau")
    assert tab.cue_tree.list_shown_texts() == ["SEQUENCE 01", "Ambiance taverne", "(coup de marteau)"]


def test_a_chosen_sound_shows_its_details_and_its_script_line(qtbot, tmp_path):
    tab = _build_tab(qtbot, tmp_path)
    tab.cue_tree.choose_sound_at_line(6)
    details = tab.details
    assert details.title_label.text() == "(coup de marteau)"
    assert (details.scene_label.text(), details.ambiance_label.text()) == ("SEQUENCE 01", "Ambiance taverne")
    assert details.words_label.text() == "hammer hit"
    with qtbot.waitSignal(tab.script_line_requested) as requested:
        details.show_in_script_button.click()
    assert requested.args == [6]


def test_a_script_change_refreshes_and_keeps_the_chosen_sound(qtbot, tmp_path):
    tab = _build_tab(qtbot, tmp_path)
    tab.cue_tree.choose_sound_at_line(6)
    tab.set_script(_analyze(tmp_path, SCRIPT_TEXT + "\n[Bruitage de pluie]"))
    assert tab.cue_tree.list_shown_texts()[-1] == "[Bruitage de pluie]"
    assert tab.cue_tree.chosen_sound.text == "(coup de marteau)"


def test_a_hidden_tab_refreshes_when_shown(qtbot, tmp_path):
    tab = _build_tab(qtbot, tmp_path)
    tab.hide()
    tab.set_script(_analyze(tmp_path, "SEQUENCE 01\n[Bruitage de pluie]"))
    assert "[Bruitage de pluie]" not in tab.cue_tree.list_shown_texts()  # not rebuilt while hidden
    tab.show()
    assert tab.cue_tree.list_shown_texts() == ["SEQUENCE 01", "No ambiance", "[Bruitage de pluie]"]
