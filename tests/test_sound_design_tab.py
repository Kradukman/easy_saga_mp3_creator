"""The Sound design feature tab: Scene ▸ Ambiance ▸ sounds, search, the chosen sound, its line in the script."""

from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QWidget

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.sound_design.library_sound_ranking import LibrarySearch
from easy_saga.core.episode.sound_design.sound_recommendations import CueRecommendations, RecommendedSound
from easy_saga.ui.application.sound_library.library_sound_drag import build_library_sounds_mime_data
from easy_saga.ui.episode.sound_design import proposals_source as proposals_source_module
from easy_saga.ui.episode.sound_design.library_recommender import LibraryRecommender
from easy_saga.ui.episode.sound_design.sound_cue_tree import COUNT_COLUMN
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
    details = tab.proposals_area.panel.sections[0].top.details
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


# ----- Recommendations ----------------------------------------------------------

_LIBRARY = [(f"/sfx/hammer_{number}.wav", 0.9 - number / 100) for number in range(1, 6)]


def _search_stand_in(query_words, excluded_paths):
    """The library's search, without models: five hammer sounds, best first."""
    found = [(path, score) for path, score in _LIBRARY if path not in excluded_paths][:3]
    return LibrarySearch(found, analysed_count=len(_LIBRARY))


def _build_recommending_tab(qtbot, tmp_path, saved=(), search=_search_stand_in, are_models_ready=lambda: True):
    tab = SoundDesignTab(saved, LibraryRecommender(None, search, are_models_ready))
    qtbot.addWidget(tab)
    tab.set_script(_analyze(tmp_path, SCRIPT_TEXT))
    tab.show()
    return tab


def _shown_paths(tab):
    return [block.recommended_sound.path for block in tab.proposals_area.panel.players]


def _top(tab):
    return tab.proposals_area.panel.sections[0].top


def _hammer_count(tab):
    return tab.cue_tree.cue_model.item(1).child(1).child(0, COUNT_COLUMN).text()  # SEQUENCE 01 ▸ taverne ▸ marteau


def test_a_cue_chosen_the_first_time_is_suggested_three_sounds_to_use_and_saved(qtbot, tmp_path):
    tab = _build_recommending_tab(qtbot, tmp_path)
    with qtbot.waitSignal(tab.recommendations_changed):
        tab.cue_tree.choose_sound_at_line(6)
        assert _top(tab).status_label.text() == "Searching your library…"  # the window does not wait
    assert _shown_paths(tab) == ["/sfx/hammer_1.wav", "/sfx/hammer_2.wav", "/sfx/hammer_3.wav"]
    assert all(block.to_use_check_box.isChecked() for block in tab.proposals_area.panel.players)
    [saved] = tab.get_sound_recommendations()
    assert (saved.line_index, saved.line_text, saved.count_to_use()) == (6, "(coup de marteau)", 3)
    assert _hammer_count(tab) == "3/3"

    with qtbot.waitSignal(tab.recommendations_changed):
        tab.proposals_area.panel.players[1].to_use_check_box.setChecked(False)
    assert tab.get_sound_recommendations()[0].sounds[1].to_use is False
    assert _hammer_count(tab) == "2/3"


def test_suggest_others_adds_the_next_ones_then_says_when_none_is_close(qtbot, tmp_path):
    tab = _build_recommending_tab(qtbot, tmp_path)
    with qtbot.waitSignal(tab.recommendations_changed):
        tab.cue_tree.choose_sound_at_line(6)
    with qtbot.waitSignal(tab.recommendations_changed):
        _top(tab).suggest_others_button.click()
    assert len(_shown_paths(tab)) == 5

    with qtbot.waitSignal(tab.recommendations_changed):
        _top(tab).suggest_others_button.click()
    assert len(_shown_paths(tab)) == 5
    assert _top(tab).status_label.text() == "No other sound of your library is close to “hammer hit”."


def test_a_removed_sound_is_not_proposed_again_and_a_dropped_file_is_added(qtbot, tmp_path):
    tab = _build_recommending_tab(qtbot, tmp_path)
    with qtbot.waitSignal(tab.recommendations_changed):
        tab.cue_tree.choose_sound_at_line(6)
    tab.proposals_area.panel.players[0].remove_button.click()
    tab.proposals_area.panel.sections[0].bottom.drop.files_dropped.emit([Path("/my/own_hammer.wav")])
    with qtbot.waitSignal(tab.recommendations_changed):
        _top(tab).suggest_button.click()

    assert _shown_paths(tab) == [
        str(Path("/my/own_hammer.wav")),
        "/sfx/hammer_2.wav",
        "/sfx/hammer_3.wav",
        "/sfx/hammer_4.wav",
    ]
    assert tab.proposals_area.panel.players[0].match_label.text() == "Added by you"


def _drop_library_sounds(section, sound_paths):
    sound_data = build_library_sounds_mime_data(sound_paths)  # kept alive for the event
    drop_event = QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, sound_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )
    section.bottom.drop.eventFilter(section, drop_event)
    return drop_event


def test_library_sounds_dropped_on_a_sound_line_are_its_sounds_to_use(qtbot, tmp_path):
    tab = _build_recommending_tab(qtbot, tmp_path, search=lambda _words, _excluded: LibrarySearch([], 5))
    door, _horn, hammer = tab.selection.sound_cues[:3]
    tab.selection.choose_lines((), (door, hammer))
    qtbot.waitUntil(lambda: len(tab.get_sound_recommendations()) == 2)  # both searched: nothing found
    sound_paths = [tmp_path / "bang.wav", tmp_path / "clang.wav"]
    for sound_path in sound_paths:
        sound_path.write_bytes(b"1234")
    sections = tab.proposals_area.panel.sections

    with qtbot.waitSignal(tab.recommendations_changed):
        assert _drop_library_sounds(sections[1], sound_paths).isAccepted()
    assert tab.proposals.find_recommendations(hammer).sounds == tuple(
        RecommendedSound(str(sound_path), None, to_use=True) for sound_path in sound_paths
    )
    assert tab.proposals.find_recommendations(door).sounds == ()  # only the line dropped on
    assert _hammer_count(tab) == "2/2"
    assert [part for part in sections[1].findChildren(QWidget) if part.acceptDrops()] == []  # its players let drops by


def test_the_button_asks_for_the_sound_library(qtbot, tmp_path):
    tab = _build_tab(qtbot, tmp_path)
    assert tab.sound_library_button.text() == "Sound library…"
    with qtbot.waitSignal(tab.sound_library_requested):
        tab.sound_library_button.click()


def test_saved_recommendations_are_shown_without_searching_again(qtbot, tmp_path):
    def no_search(_words, _excluded):
        raise AssertionError("searched again")

    saved = (CueRecommendations(6, "(coup de marteau)", (RecommendedSound("/sfx/hammer_1.wav", 0.8, False),)),)
    tab = _build_recommending_tab(qtbot, tmp_path, saved, search=no_search)
    assert _hammer_count(tab) == "0/1"
    tab.cue_tree.choose_sound_at_line(6)
    assert _shown_paths(tab) == ["/sfx/hammer_1.wav"]
    assert not tab.proposals_area.panel.players[0].to_use_check_box.isChecked()
    assert not tab.proposals.recommender.is_searching()


def test_without_the_sound_models_the_panel_says_where_to_get_them(qtbot, tmp_path):
    tab = _build_recommending_tab(qtbot, tmp_path, are_models_ready=lambda: False)
    tab.cue_tree.choose_sound_at_line(6)
    assert "Tools ▸ Sound analysis…" in _top(tab).status_label.text()
    assert tab.get_sound_recommendations() == ()


def test_several_sounds_chosen_are_searched_one_at_a_time_each_with_its_own_buttons(qtbot, tmp_path):
    running, most_running = [], []

    def search(query_words, excluded_paths):
        running.append(query_words)
        most_running.append(len(running))
        found = _search_stand_in(query_words, excluded_paths)
        running.remove(query_words)
        return found

    tab = _build_recommending_tab(qtbot, tmp_path, search=search)
    tab.selection.choose_lines((), tab.selection.sound_cues)
    sections = tab.proposals_area.panel.sections
    assert [section.line for section in sections] == list(tab.selection.sound_cues)
    qtbot.waitUntil(lambda: all(len(section.players) == 3 for section in sections))
    assert max(most_running) == 1
    assert sections[0].header_button.text() == "Sounds of [Bruitage de porte] (3)"
    assert not sections[0].top.details.isVisible()
    sections[1].top.suggest_others_button.click()
    qtbot.waitUntil(lambda: len(sections[1].players) == 5)
    assert len(sections[0].players) == 3
    sections[2].bottom.drop.files_dropped.emit([Path("/my/own.wav")])
    assert [len(section.players) for section in sections] == [3, 5, 4, 3, 3][: len(sections)]
    assert tab.cue_tree.chosen_sound == tab.selection.sound_cues[0]


def test_add_sound_files_is_the_keyboard_way_of_a_drop(qtbot, tmp_path, monkeypatch):
    tab = _build_recommending_tab(qtbot, tmp_path)
    with qtbot.waitSignal(tab.recommendations_changed):
        tab.cue_tree.choose_sound_at_line(6)
    monkeypatch.setattr(proposals_source_module, "ask_audio_files", lambda *_args: [Path("/my/own_hammer.wav")])

    with qtbot.waitSignal(tab.recommendations_changed):
        tab.proposals_area.panel.sections[0].bottom.add_files_button.click()

    assert str(Path("/my/own_hammer.wav")) in _shown_paths(tab)
