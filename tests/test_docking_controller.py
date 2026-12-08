"""The areas of the window: undocked, merged, docked elsewhere, put back, remembered."""

from dataclasses import replace

import numpy
import pytest
import soundfile
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication, QMessageBox, QSplitter, QWidget

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, TakeKind, build_rush_transcript
from easy_saga.core.episode.sound_design.library_sound_ranking import LibrarySearch
from easy_saga.i18n import LanguageManager
from easy_saga.ui.common.audio_block import find_block_to_play
from easy_saga.ui.common.audio_player_block import AudioPlayerBlock
from easy_saga.ui.common.docking.area_move_menu import build_area_move_menu
from easy_saga.ui.common.docking.area_drag import AreaDrag, find_drop_side
from easy_saga.ui.common.docking.dock_layout import DropSide
from easy_saga.ui.common.docking.dockable_area import is_logically_inside
from easy_saga.ui.common.docking.area_titles import AREA_KEYS
from easy_saga.ui.episode.episode_page import RUSHES_TAB_INDEX, SCRIPT_SECTION, SCRIPT_TAB_INDEX, SOUND_DESIGN_TAB_INDEX
from easy_saga.ui.episode.rushes.rushes_section import CHARACTERS_TAB_INDEX, TAKES_TAB_INDEX
from easy_saga.ui.main_window import MainWindow
from easy_saga.ui.navigation.navigation_layout import ACTORS_PAGE_KEY
from script_tab_fixtures import CHARACTERS_SCRIPT_TEXT

TABLE, PLAYER = "rushes.takes.table", "rushes.takes.player"


@pytest.fixture
def window(qtbot):
    return _open_window(qtbot)


def _open_window(qtbot):
    main_window = MainWindow(LanguageManager())
    qtbot.addWidget(main_window)
    main_window.show()
    qtbot.waitExposed(main_window)
    main_window.show_episode_tab(RUSHES_TAB_INDEX)
    main_window.episode_pages.get_current_episode_page().rushes_section.show_tab(TAKES_TAB_INDEX)
    return main_window


def _takes_tab(window):
    return window.episode_pages.get_current_episode_page().rushes_section.takes_tab


def _get_area(window, area_key):
    return window.docking.areas[area_key]


def test_an_undocked_area_gets_a_window_and_comes_back_to_its_place(window):
    tab = _takes_tab(window)
    splitter = tab.findChild(QSplitter)
    sizes = splitter.sizes()
    tab.player_area.undock()
    assert tab.player_area.window() is not window and tab.player_area.window().isVisible()
    assert tab.player_area.isVisible() and tab.player_area.is_away()
    assert tab.player_area.home.strip_button.isVisible()
    assert tab.player_area.window().windowTitle() == "Take player"
    tab.player_area.home.strip_button.click()
    assert tab.player_area.window() is window and not tab.player_area.is_away()
    assert tab.player_area.isVisible() and not tab.player_area.home.strip_button.isVisible()
    assert splitter.sizes() == sizes


def test_two_windows_merge_and_split_again(window, qtbot):
    tab = _takes_tab(window)
    tab.table_area.undock()
    tab.player_area.undock()
    assert not tab.player_area.title_bar.undock_button.isVisible()  # alone in its window
    tab.player_area.dock_on(tab.table_area, DropSide.BELOW)
    merged_window = tab.table_area.window()
    assert tab.player_area.window() is merged_window and merged_window is not window
    assert tab.player_area.isVisible() and tab.player_area.title_bar.undock_button.isVisible()
    tab.player_area.undock()
    assert tab.player_area.window() not in (merged_window, window)
    tab.player_area.dock_on(tab.table_area, DropSide.TAB)
    merged_window = tab.table_area.window()
    merged_window.close()  # all back
    qtbot.waitUntil(lambda: tab.table_area.window() is window and tab.player_area.window() is window)
    assert tab.table_area.isVisible() and tab.player_area.isVisible()


def test_docked_in_another_feature_and_put_back(window):
    player, tree = _get_area(window, PLAYER), _get_area(window, "tree")
    player.dock_on(tree, DropSide.BELOW)
    assert player.window() is window and tree.home.isAncestorOf(player) and player.isVisible()
    assert is_logically_inside(player, _takes_tab(window))
    assert window.docking.layout.get_host_key(PLAYER) == "home:tree"
    player.title_bar.put_back_button.click()
    assert _takes_tab(window).isAncestorOf(player) and not player.is_away()


def test_a_place_inside_itself_is_refused(window):
    takes, table = _get_area(window, "rushes.takes"), _get_area(window, TABLE)
    assert not takes.can_dock_on(table)
    takes.dock_on(table, DropSide.LEFT)
    assert not takes.is_away()


def test_a_drag_docks_on_the_area_under_the_mouse(window):
    player, tree = _get_area(window, PLAYER), _get_area(window, "tree")
    drag = AreaDrag(player)
    center = QPointF(tree.mapToGlobal(tree.rect().center()))
    drag.move_to(center)
    assert drag._highlight is not None and drag._highlight.parentWidget() is tree
    drag.drop_at(center)
    assert tree.home.isAncestorOf(player)


def test_a_drag_outside_the_windows_undocks_there(window):
    player = _get_area(window, PLAYER)
    outside = QPointF(window.frameGeometry().bottomRight() + QPoint(50, 50))
    AreaDrag(player).drop_at(outside)
    assert player.window() is not window


def test_the_nearest_side_is_taken():
    sides = {(5, 50): DropSide.LEFT, (95, 50): DropSide.RIGHT, (50, 5): DropSide.ABOVE, (50, 95): DropSide.BELOW}
    for (x, y), side in sides.items():
        assert find_drop_side(100, 100, QPoint(x, y)) is side
    assert find_drop_side(100, 100, QPoint(50, 50)) is DropSide.TAB


def test_the_layout_comes_back_at_the_next_launch(qtbot):
    window = _open_window(qtbot)
    tab = _takes_tab(window)
    tab.table_area.undock()
    tab.player_area.dock_on(tab.table_area, DropSide.BELOW)
    tab.table_area.window().setGeometry(60, 70, 500, 400)
    window.resize(700, 620)
    window.close()
    assert not tab.table_area.window().isVisible()
    reopened = MainWindow(LanguageManager())
    qtbot.addWidget(reopened)
    reopened.show()
    qtbot.waitExposed(reopened)
    tab = _takes_tab(reopened)
    assert tab.table_area.window() is tab.player_area.window() is not reopened
    assert tab.player_area.isVisible()
    assert tab.table_area.window().size().toTuple() == (500, 400)
    assert reopened.size().toTuple() == (700, 620)


def test_windows_closed_by_the_quit_before_the_main_window_stay_in_the_layout(window, qtbot):
    tab = _takes_tab(window)
    tab.player_area.undock()
    tab.player_area.window().close()
    window.close()
    qtbot.wait(20)
    assert window.docking.layout.is_away(PLAYER)


def test_a_cancelled_quit_shows_the_windows_again(window, qtbot, monkeypatch):
    tab = _takes_tab(window)
    tab.player_area.undock()
    monkeypatch.setattr(window.project_files, "confirm_unsaved_changes", lambda: False)
    tab.player_area.window().close()
    window.close()
    assert tab.player_area.isVisible() and tab.player_area.window() is not window


def test_another_episode_takes_its_place(window):
    first_tab = _takes_tab(window)
    first_tab.player_area.undock()
    dock_window = first_tab.player_area.window()
    window.episode_pages.add_new_episode()
    second_tab = _takes_tab(window)
    assert second_tab is not first_tab
    assert second_tab.player_area.window() is dock_window and second_tab.player_area.isVisible()
    assert first_tab.isAncestorOf(first_tab.player_area) and not first_tab.player_area.is_away()
    window.episode_pages.show_neighbor_episode(-1)
    assert first_tab.player_area.window() is dock_window


def test_removing_an_episode_keeps_the_areas_of_the_app(window, qtbot, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.StandardButton.Yes)
    window.episode_pages.add_new_episode()
    tree = _get_area(window, "tree")
    _get_area(window, PLAYER).undock()
    tree.dock_on(_get_area(window, TABLE), DropSide.LEFT)
    window.episode_pages.close_current_episode()
    qtbot.wait(20)
    assert _takes_tab(window).table_area.home.isAncestorOf(tree)  # followed to the episode left
    assert window.sidebar is not None and _get_area(window, PLAYER).isVisible()


def test_a_part_shown_elsewhere_is_up_to_date_while_its_tab_is_hidden(window):
    tab = _takes_tab(window)
    tab.player_area.undock()
    window.show_page(ACTORS_PAGE_KEY)
    assert not tab.isVisible() and tab.is_shown_anywhere()
    tab._needs_refresh = True
    tab.refresh_if_needed()
    assert not tab._needs_refresh


def test_shortcuts_of_the_tab_follow_the_area(window):
    player = _get_area(window, PLAYER)
    player.undock()
    assert player._borrowed_shortcuts  # Space
    assert window.menus.save_project_action in player.window().actions()
    player.put_back()
    assert not player._borrowed_shortcuts


def test_put_everything_back(window):
    _get_area(window, TABLE).undock()
    _get_area(window, PLAYER).dock_on(_get_area(window, "tree"), DropSide.TAB)
    window.docking.put_everything_back()
    assert not window.docking.layout.trees and _takes_tab(window).isAncestorOf(_get_area(window, PLAYER))


def _open_script(window, qtbot, tmp_path):
    script_path = tmp_path / "Scenes.txt"
    script_path.write_text("SEQUENCE 01\nNELI -- Ici.\nJOE -- Oui.\nSEQUENCE 02\nNELI -- Vite.", encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    script_tab = window.episode_pages.get_current_script_tab()
    qtbot.waitUntil(lambda: len(script_tab.script_editor.list_element_blocks()) == 5)
    window.show_episode_tab(SCRIPT_TAB_INDEX)
    return script_tab


def test_every_area_has_a_title_and_every_title_an_area(window):
    assert set(window.docking.areas) == AREA_KEYS


def test_every_area_undocks_and_comes_back(window):
    for area in list(window.docking.areas.values()):
        home_parent = area.home.parentWidget()
        area.undock()
        assert area.window() not in (window, window.sound_library_window) and area.isVisible(), area.area_key
        area.put_back()
        assert area.home.isAncestorOf(area) and area.home.parentWidget() is home_parent, area.area_key
    assert not window.docking.layout.trees


def test_the_rush_characters_takes_merge_with_the_characters_and_dock_in_the_script(window):
    takes, characters = _get_area(window, "rushes.characters.takes"), _get_area(window, "rushes.characters.list")
    characters.undock()
    takes.undock()
    takes.dock_on(characters, DropSide.RIGHT)
    assert takes.window() is characters.window() is not window
    lines = _get_area(window, "script.characters.lines")
    takes.dock_on(lines, DropSide.BELOW)
    assert lines.home.isAncestorOf(takes) and characters.window() is not window


def test_a_section_opened_elsewhere_leaves_the_next_one_shown(window):
    page = window.episode_pages.get_current_episode_page()
    page.rushes_section.undock()
    assert page.get_current_section() == SCRIPT_SECTION  # the first one still here
    window.show_episode_tab(RUSHES_TAB_INDEX)
    assert page.get_current_section() == SCRIPT_SECTION and page.section_tab_bar.currentIndex() == 0
    assert page.rushes_section.isVisible() and page.rushes_section.title_bar.isVisible()
    page.rushes_section.put_back()
    assert not page.rushes_section.title_bar.isVisible()
    window.show_episode_tab(RUSHES_TAB_INDEX)
    assert page.section_pages.currentWidget() is page.rushes_section


def test_every_section_open_elsewhere_still_leaves_a_message(window):
    page = window.episode_pages.get_current_episode_page()
    sections = (page.script_tab, page.rushes_section, page.sound_design_tab, page.montage_section, page.finish_section)
    for section in sections:
        section.undock()
    assert page.section_pages.currentWidget().home.message.isVisible()
    page.montage_section.put_back()
    assert page.montage_section.isVisible()


def test_a_project_page_opened_elsewhere_stays_while_an_episode_is_shown(window):
    window.show_page(ACTORS_PAGE_KEY)
    window.actors_page.undock()
    assert window.pages_stack.currentWidget() is window.episode_pages and window.actors_page.isVisible()


def test_a_button_menu_opens_a_rushes_page_elsewhere(window):
    section = window.episode_pages.get_current_episode_page().rushes_section
    takes_button = section.view_selector.view_buttons["takes"]
    section.page_buttons.build_page_menu(takes_button).actions()[0].trigger()
    assert section.takes_tab.is_away() and section.tab_pages.currentWidget() is section.rushes_tab
    section.show_tab(TAKES_TAB_INDEX)
    assert section.view_selector.view_buttons["rushes"].isChecked()
    section.page_buttons.build_page_menu(takes_button).actions()[0].trigger()
    assert not section.takes_tab.is_away()


def test_the_lists_beside_the_script_text(window, qtbot, tmp_path):
    script_tab = _open_script(window, qtbot, tmp_path)
    script_tab.show_view("dialog")
    script_tab.occurrence_page.undock()
    assert script_tab.views.current_view_key == "script" and script_tab.script_editor.isVisible()
    script_tab.show_view("scene")  # the window shows the scenes, the script stays here
    assert script_tab.views.current_view_key == "script" and script_tab.views.list_view_key == "scene"
    script_tab.views.go_to_script_line(4)
    assert script_tab.views.get_current_script_line() == 4


def test_the_toolbars_follow_the_script_text(window, qtbot, tmp_path):
    script_tab = _open_script(window, qtbot, tmp_path)
    text_area = script_tab.text_area
    text_area.undock()
    assert text_area.isAncestorOf(script_tab.script_tools_row) and script_tab.editor_toolbar.isVisible()
    script_tab.show_view("dialog")
    assert script_tab.views.current_view_key == "dialog" and script_tab.script_editor.isVisible()
    script_tab.go_to_line(4)  # in its window: the list stays here
    assert script_tab.views.current_view_key == "dialog"
    text_area.put_back()
    script_tab.show_script_tab()
    assert script_tab.script_page.layout().indexOf(script_tab.script_tools_row) == 1
    assert script_tab.script_editor.isVisible()


def test_hiding_the_scenes_leaves_undocked_ones_open(window):
    script_tab = window.episode_pages.get_current_script_tab()
    script_tab.scene_panel.undock()
    script_tab.navigator.set_scenes_shown(False)
    assert script_tab.scene_panel.isVisible()


def test_the_view_menu_lists_the_areas_shown_and_away(window):
    menu = window.menus.undock_menu
    window.docking_menu.fill()
    actions = {action.text(): action for action in menu.actions()}
    assert "Takes table" in actions and "Edit and Mix" not in actions
    actions["Takes table"].trigger()
    assert _get_area(window, TABLE).is_away()
    window.show_page(ACTORS_PAGE_KEY)
    window.docking_menu.fill()
    assert next(action for action in menu.actions() if action.text() == "Takes table").isChecked()
    window.menus.put_everything_back_action.trigger()
    assert not _get_area(window, TABLE).is_away()


def test_the_library_and_the_hidden_tree_come_back(qtbot):
    window = _open_window(qtbot)
    window.sound_library_window.show_window()
    window.menus.toggle_project_tree_action.trigger()
    window.close()
    assert not window.sound_library_window.isVisible()
    reopened = _open_window(qtbot)
    assert reopened.sound_library_window.isVisible() and not reopened.sidebar.isVisible()


def test_the_titles_follow_the_language(window):
    tab = _takes_tab(window)
    tab.player_area.undock()
    window._change_language("fr")
    QApplication.processEvents()
    texts = (tab.table_area.title_bar.title_label.text(), tab.player_area.window().windowTitle())
    window._change_language("en")
    assert texts == ("Tableau des prises", "Lecteur de prise")


def test_a_project_page_open_elsewhere_is_brought_to_the_front(window):
    window.actors_page.undock()
    title = window.windowTitle()
    window.show_page(ACTORS_PAGE_KEY)
    assert window.pages_stack.currentWidget() is window.episode_pages and window.windowTitle() == title


def test_space_reaches_the_player_docked_elsewhere_even_with_its_tab_hidden(window):
    tab = _takes_tab(window)
    block = AudioPlayerBlock()
    tab.block_layout.insertWidget(0, block)
    tab.player_area.undock()
    block.show()
    block.activated.emit()
    assert find_block_to_play(tab) is block
    window.show_page(ACTORS_PAGE_KEY)
    assert block.isVisible() and find_block_to_play(tab) is block


def test_a_block_hidden_with_its_area_stops_sounding(window, monkeypatch):
    tab = _takes_tab(window)
    block = AudioPlayerBlock()
    tab.block_layout.insertWidget(0, block)
    block.show()
    pauses = []
    monkeypatch.setattr(block.playback, "pause", lambda: pauses.append(True))
    tab.player_area.dock_on(_get_area(window, "rushes.characters.list"), DropSide.BELOW)
    pauses.clear()
    window.show_page(ACTORS_PAGE_KEY)  # its tab was not shown either: nothing to pause
    window.show_episode_tab(RUSHES_TAB_INDEX)
    window.episode_pages.get_current_episode_page().rushes_section.show_tab(CHARACTERS_TAB_INDEX)
    assert block.isVisible()
    window.show_page(ACTORS_PAGE_KEY)
    assert not block.isVisible() and pauses


def test_the_tree_docked_in_an_episode_follows_to_the_next_one(window):
    tree = _get_area(window, "tree")
    tree.dock_on(_get_area(window, TABLE), DropSide.LEFT)
    window.episode_pages.add_new_episode()
    assert _takes_tab(window).table_area.home.isAncestorOf(tree)


def test_an_episode_area_docked_in_a_project_page_follows_the_episode(window):
    _get_area(window, PLAYER).dock_on(_get_area(window, "actors.card"), DropSide.BELOW)
    first_tab = _takes_tab(window)
    window.episode_pages.add_new_episode()
    second_player = _takes_tab(window).player_area
    assert window.actors_page.isAncestorOf(second_player) and second_player is not first_tab.player_area
    assert first_tab.isAncestorOf(first_tab.player_area)


def _open_script_with_takes(window, qtbot, tmp_path):
    """Script ▸ Characters of an episode with one rush, whose clips are takes of each dialog."""
    script_path = tmp_path / "Takes.txt"
    script_lines = ["SEQUENCE 01", "Neli - Ici.", "Joe - Oui.", "Neli - Vite !", "Joe - Encore ?", "Joe - On y va."]
    script_path.write_text("\n".join(script_lines), encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    script_tab = window.episode_pages.get_current_script_tab()
    qtbot.waitUntil(lambda: script_tab.state.corrected_script.character_names == ("Joe", "Neli"))
    window.show_episode_tab(SCRIPT_TAB_INDEX)
    page = window.episode_pages.get_current_episode_page()
    rush_path = tmp_path / "take.wav"
    soundfile.write(str(rush_path), numpy.zeros(16000 * 6, dtype="float32"), 16000)
    page.rushes_tab.add_rush_files([rush_path])
    qtbot.waitUntil(lambda: page.rushes_tab.blocks and page.rushes_tab.blocks[0].is_loaded(), timeout=10000)
    dialogs = page.rushes_tab.dialog_linking.dialog_lines
    clips = tuple(SubtitleSegment(row, row + 0.5, dialog.text) for row, dialog in enumerate(dialogs))
    marks = tuple(ClipMarks(ClipLink(dialog.line_index, dialog.text), TakeKind.GOOD) for dialog in dialogs)
    transcript = replace(build_rush_transcript(rush_path, "fr", clips), clip_marks=marks)
    page.rushes_tab.blocks[0].transcript_panel.show_transcript(transcript)
    page.rushes_tab.rushes_changed.emit()
    script_tab.show_view("character")
    return page, script_tab.character_overview


def test_the_takes_docked_in_script_characters_follow_the_line_chosen_there(window, qtbot, tmp_path):
    page, overview = _open_script_with_takes(window, qtbot, tmp_path)
    takes_panel = page.rushes_section.characters_tab.takes_panel
    _get_area(window, "rushes.characters.takes").dock_on(overview.lines_area, DropSide.RIGHT)
    assert takes_panel.isVisible()

    overview.select_character_named("Neli")
    assert takes_panel.players == []  # nothing until a dialog
    lines_table = overview.character_lines_table
    lines_table.selectRow(1)
    assert [block.row for block in takes_panel.players] == [2]
    lines_table.selectRow(0)
    assert [block.row for block in takes_panel.players] == [0]

    overview.select_character_named("Joe")
    assert takes_panel.players == []


def test_script_and_rushes_choose_the_same_character_and_dialog(window, qtbot, tmp_path):
    page, overview = _open_script_with_takes(window, qtbot, tmp_path)
    overview.select_character_named("Neli")
    overview.character_lines_table.selectRow(1)
    characters_tab = page.rushes_section.characters_tab
    assert characters_tab.takes_panel.players == []  # not on screen: not built

    window.show_episode_tab(RUSHES_TAB_INDEX)
    page.rushes_section.show_tab(CHARACTERS_TAB_INDEX)
    assert [block.row for block in characters_tab.takes_panel.players] == [2]
    assert characters_tab.dialog_lists.characters_table.chosen_row.speaker == "Neli"
    characters_tab.select_character("Joe")
    characters_tab.choose_dialog(0)
    assert overview.get_current_character_name() == "Joe"
    assert len(overview.character_lines_table.get_selected_line_indexes()) == 1
    page.rushes_section.show_tab(TAKES_TAB_INDEX)
    assert page.rushes_section.takes_tab.get_chosen_speaker() == "Joe"


def test_all_characters_picked_in_the_takes_tab_stays(window, qtbot, tmp_path):
    page, overview = _open_script_with_takes(window, qtbot, tmp_path)
    takes_tab = page.rushes_section.takes_tab
    window.show_episode_tab(RUSHES_TAB_INDEX)
    page.rushes_section.show_tab(TAKES_TAB_INDEX)
    takes_tab.select_character(None)
    takes_tab.character_combo.activated.emit(0)
    overview.select_character_named("Joe")
    assert takes_tab.get_chosen_speaker() is None

    takes_tab.select_character("Neli")
    takes_tab.character_combo.activated.emit(takes_tab.character_combo.currentIndex())
    assert overview.get_current_character_name() == "Neli"


def test_a_search_that_hides_the_chosen_character_keeps_it_chosen(window, qtbot, tmp_path):
    page, overview = _open_script_with_takes(window, qtbot, tmp_path)
    overview.select_character_named("Joe")
    page.rushes_section.characters_tab.refresh()
    dialog_lists = page.rushes_section.characters_tab.dialog_lists
    dialog_lists.character_search_field.setText("neli")
    overview.character_search_field.setText("neli")
    assert page.selection.character_name == "Joe"
    dialog_lists.character_search_field.clear()
    assert dialog_lists.characters_table.chosen_row.speaker == "Joe"


def test_the_chosen_line_follows_a_script_edit_and_a_renaming(window, qtbot, tmp_path):
    page, overview = _open_script_with_takes(window, qtbot, tmp_path)
    overview.select_character_named("Neli")
    overview.character_lines_table.selectRow(1)
    page.script_tab.renaming.rename_character("Neli", "Nelly")
    assert page.selection.character_name == overview.get_current_character_name() == "Nelly"
    assert page.selection.dialog_line is not None and page.selection.dialog_line.text == "Vite !"
    assert len(overview.character_lines_table.get_selected_line_indexes()) == 1


def test_takes_docked_after_a_line_is_chosen_show_it_and_a_search_in_the_lines_keeps_it(window, qtbot, tmp_path):
    page, overview = _open_script_with_takes(window, qtbot, tmp_path)
    overview.select_character_named("Neli")
    overview.character_lines_table.selectRow(1)
    takes_area = _get_area(window, "rushes.characters.takes")
    takes_area.dock_on(overview.lines_area, DropSide.RIGHT)
    takes_panel = page.rushes_section.characters_tab.takes_panel
    assert [block.row for block in takes_panel.players] == [2]

    overview.lines_search_field.setText("ici")  # hides the chosen line
    assert page.selection.dialog_line.text == "Vite !" and [block.row for block in takes_panel.players] == [2]
    overview.lines_search_field.clear()
    assert overview.character_lines_table.get_selected_line_indexes() == [page.selection.dialog_line.line_index]


def test_an_undocked_takes_window_follows_the_line_chosen(window, qtbot, tmp_path):
    page, overview = _open_script_with_takes(window, qtbot, tmp_path)
    _get_area(window, "rushes.characters.takes").undock()
    overview.select_character_named("Joe")
    overview.character_lines_table.selectRow(0)
    assert [block.row for block in page.rushes_section.characters_tab.takes_panel.players] == [1]


def _open_text_with_takes(window, qtbot, tmp_path):
    """The script's text, the takes of the dialog docked beside it."""
    page, _overview = _open_script_with_takes(window, qtbot, tmp_path)
    script_tab = page.script_tab
    script_tab.show_view("script")
    _get_area(window, "rushes.characters.takes").dock_on(script_tab.text_area, DropSide.RIGHT)
    return page, script_tab, page.rushes_section.characters_tab.takes_panel


def _click_text(qtbot, script_tab, text):
    """A click on the editor's first line with this text."""
    editor = script_tab.script_editor
    cursor = editor.document().find(text)
    assert not cursor.isNull(), text  # a null cursor given to Qt would crash
    cursor.clearSelection()
    editor.setTextCursor(cursor)
    qtbot.mouseClick(editor.viewport(), Qt.MouseButton.LeftButton, pos=editor.cursorRect().center())


def test_the_takes_follow_the_cursor_in_the_script_text(window, qtbot, tmp_path):
    page, script_tab, takes_panel = _open_text_with_takes(window, qtbot, tmp_path)

    def list_takes():
        return [block.row for block in takes_panel.players]

    _click_text(qtbot, script_tab, "Vite")
    qtbot.waitUntil(lambda: list_takes() == [2])
    assert page.selection.character_name == "Neli"
    assert script_tab.character_overview.get_current_character_name() == "Neli"
    _click_text(qtbot, script_tab, "Joe")  # the name of the first Joe's speech
    qtbot.waitUntil(lambda: list_takes() == [1])
    _click_text(qtbot, script_tab, "SEQUENCE")  # no speech: unchanged
    qtbot.wait(300)
    assert list_takes() == [1] and page.selection.character_name == "Joe"
    _click_text(qtbot, script_tab, "On y va")  # joined with the line before, in one dialog
    qtbot.waitUntil(lambda: list_takes() == [3])

    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.Start)  # not the user: unchanged
    qtbot.wait(300)
    assert list_takes() == [3]
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Down)
    qtbot.waitUntil(lambda: list_takes() == [0])

    _click_text(qtbot, script_tab, "Vite")
    qtbot.waitUntil(lambda: list_takes() == [2])
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Escape)  # the read view
    _click_text(qtbot, script_tab, "Oui")
    qtbot.waitUntil(lambda: list_takes() == [1])


def test_the_dialog_being_typed_is_chosen_once_the_script_is_analyzed(window, qtbot, tmp_path):
    page, script_tab, _takes_panel = _open_text_with_takes(window, qtbot, tmp_path)
    _click_text(qtbot, script_tab, "Vite")
    qtbot.waitUntil(lambda: page.selection.dialog_line is not None)
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.EndOfBlock)
    qtbot.keyClicks(script_tab.script_editor, " Allez")
    assert script_tab.script_editor.has_pending_change()
    qtbot.waitUntil(
        lambda: page.selection.dialog_line is not None and page.selection.dialog_line.text.endswith("Allez"),
        timeout=3000,
    )
    assert page.selection.character_name == "Neli"


def test_a_line_shown_from_a_list_chooses_its_dialog(window, qtbot, tmp_path):
    page, script_tab, takes_panel = _open_text_with_takes(window, qtbot, tmp_path)
    script_tab.go_to_line(2)
    qtbot.waitUntil(lambda: [block.row for block in takes_panel.players] == [1])
    assert page.selection.character_name == "Joe"


def test_a_click_in_the_original_text_chooses_its_dialog(window, qtbot, tmp_path):
    page, script_tab, _takes_panel = _open_text_with_takes(window, qtbot, tmp_path)
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Escape)
    script_tab.show_original_action.trigger()
    text_view = script_tab.script_text_view
    text_view.setTextCursor(QTextCursor(text_view.document().findBlockByNumber(3)))
    qtbot.mouseClick(text_view.viewport(), Qt.MouseButton.LeftButton, pos=text_view.cursorRect().center())
    qtbot.waitUntil(lambda: page.selection.dialog_line is not None)
    assert page.selection.dialog_line.text == "Vite !"


def test_a_shared_line_is_its_own_character_until_the_user_splits_it(window, qtbot, tmp_path):
    script_path = tmp_path / "Shared.txt"
    lines = [*CHARACTERS_SCRIPT_TEXT.split("\n"), "[Bruitage de porte]", "Lala - Vite !"]
    script_path.write_text("\n".join(lines), encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    script_tab = window.episode_pages.get_current_script_tab()
    qtbot.waitUntil(lambda: "Joe + Lala" in script_tab.state.corrected_script.character_names)
    window.show_episode_tab(SCRIPT_TAB_INDEX)
    selection = script_tab.selection
    _click_text(qtbot, script_tab, "Oh no")
    qtbot.waitUntil(lambda: selection.character_name == "Joe + Lala")
    _click_text(qtbot, script_tab, "porte")  # a sound: unchanged
    qtbot.wait(300)
    assert selection.dialog_line.text == "Oh no, not that !"

    decisions = script_tab.state.character_decisions.with_split("Joe + Lala", ("Joe", "Lala"))
    script_tab.corrections.change_character_decisions(decisions)
    assert selection.character_name == "" and selection.dialog_line is None  # not replaced by one of them
    _click_text(qtbot, script_tab, "Oh no")
    qtbot.waitUntil(lambda: selection.character_name == "Joe")
    assert selection.dialog_line.speakers == ("Joe", "Lala")


def _select_text(qtbot, script_tab, first_text, last_text):
    """A selection in the editor, from the start of a line with this text to the end of another, with the mouse."""
    editor = script_tab.script_editor
    first_cursor = editor.document().find(first_text)
    first_cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
    last_position = editor.document().find(last_text, first_cursor).selectionEnd()
    first_cursor.setPosition(last_position, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(first_cursor)
    qtbot.keyPress(editor, Qt.Key.Key_Shift)


def _list_rows(takes_panel):
    return [block.row for block in takes_panel.players]


def test_lines_of_several_characters_selected_in_the_script_show_all_their_takes(window, qtbot, tmp_path):
    page, script_tab, takes_panel = _open_text_with_takes(window, qtbot, tmp_path)
    takes_tab = page.rushes_section.takes_tab
    _get_area(window, "rushes.takes").undock()
    _select_text(qtbot, script_tab, "Neli", "Vite")  # Neli, Joe, Neli
    qtbot.waitUntil(lambda: _list_rows(takes_panel) == [0, 1, 2])
    assert [section.header_button.text() for section in takes_panel.sections] == [
        "Takes of Neli: Ici. (1)",
        "Takes of Joe: Oui. (1)",
        "Takes of Neli: Vite ! (1)",
    ]
    assert not takes_panel.sections[0].bottom.isVisible()
    assert [row[0] for row in takes_tab.takes_table.list_shown_rows()] == ["Ici.", "Oui.", "Vite !"]
    assert takes_tab.get_chosen_speaker() is None

    _click_text(qtbot, script_tab, "Oui")  # one line again
    qtbot.waitUntil(lambda: _list_rows(takes_panel) == [1])
    assert [row[0] for row in takes_tab.takes_table.list_shown_rows()] == ["Oui."]
    assert takes_panel.sections[0].bottom.isVisible()

    script_tab.show_view("character")  # there, the character leads
    script_tab.character_overview.select_character_named("Neli")
    assert [row[0] for row in takes_tab.takes_table.list_shown_rows()] == ["Ici.", "Vite !"]
    assert _list_rows(takes_panel) == [1]  # docked beside the text, hidden now: brought up to date once shown
    script_tab.show_view("script")
    assert _list_rows(takes_panel) == []


def test_the_character_already_selected_leads_again_when_clicked(window, qtbot, tmp_path):
    page, script_tab, _takes_panel = _open_text_with_takes(window, qtbot, tmp_path)
    _select_text(qtbot, script_tab, "Neli", "Vite")
    qtbot.waitUntil(lambda: len(page.selection.dialogs) == 3)
    assert page.selection.do_dialogs_lead and page.selection.character_name == "Neli"
    tree = script_tab.character_overview.characters_tree
    tree.clicked.emit(tree.currentIndex())
    assert page.selection.dialogs == () and not page.selection.do_dialogs_lead


def test_a_selection_ending_at_the_start_of_a_line_leaves_it(window, qtbot, tmp_path):
    page, script_tab, takes_panel = _open_text_with_takes(window, qtbot, tmp_path)
    _click_text(qtbot, script_tab, "Oui")
    editor = script_tab.script_editor
    editor.moveCursor(QTextCursor.MoveOperation.StartOfBlock)
    qtbot.keyClick(editor, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)  # to the start of the next line
    qtbot.waitUntil(lambda: _list_rows(takes_panel) == [1])


def test_several_lines_selected_in_script_characters_show_their_takes(window, qtbot, tmp_path):
    page, overview = _open_script_with_takes(window, qtbot, tmp_path)
    takes_panel = page.rushes_section.characters_tab.takes_panel
    _get_area(window, "rushes.characters.takes").dock_on(overview.lines_area, DropSide.RIGHT)
    overview.select_character_named("Neli")
    overview.character_lines_table.selectAll()
    assert _list_rows(takes_panel) == [0, 2]
    assert len(overview.character_lines_table.get_selected_line_indexes()) == 2
    assert page.selection.character_name == "Neli"


def test_rows_of_several_characters_selected_in_the_dialog_list_show_their_takes(window, qtbot, tmp_path):
    page, script_tab, takes_panel = _open_text_with_takes(window, qtbot, tmp_path)
    script_tab.show_view("dialog")
    _get_area(window, "rushes.characters.takes").dock_on(script_tab.occurrence_page, DropSide.RIGHT)
    script_tab.occurrence_table.selectAll()
    assert _list_rows(takes_panel) == [0, 1, 2, 3]


def test_the_chosen_dialogs_stay_chosen_when_a_line_is_typed_above_them(window, qtbot, tmp_path):
    page, script_tab, _takes_panel = _open_text_with_takes(window, qtbot, tmp_path)
    _select_text(qtbot, script_tab, "Joe", "Vite")
    qtbot.waitUntil(lambda: [line.text for line in page.selection.dialogs] == ["Oui.", "Vite !"])
    editor = script_tab.script_editor
    first_indexes = [line.line_index for line in page.selection.dialogs]
    typing_cursor = QTextCursor(editor.document().find("SEQUENCE").block())
    typing_cursor.insertText("Avant")
    typing_cursor.insertBlock()
    editor.flush_pending_change()
    assert [line.text for line in page.selection.dialogs] == ["Oui.", "Vite !"]
    assert [line.line_index for line in page.selection.dialogs] != first_indexes


def test_a_sound_line_of_the_script_is_chosen_in_the_sound_design_tree_and_the_dialogs_stay(window, qtbot, tmp_path):
    script_path = tmp_path / "Sounds.txt"
    lines = [*CHARACTERS_SCRIPT_TEXT.split("\n"), "[Bruitage de porte]", "Lala - Vite !", "[Bruitage de pas]"]
    script_path.write_text("\n".join(lines), encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    script_tab = window.episode_pages.get_current_script_tab()
    qtbot.waitUntil(lambda: "Joe" in script_tab.state.corrected_script.character_names)
    window.show_episode_tab(SCRIPT_TAB_INDEX)
    page = window.episode_pages.get_current_episode_page()
    tree, selection = page.sound_design_tab.cue_tree, page.selection
    page.sound_design_tab.refresh()
    qtbot.waitUntil(lambda: len(script_tab.script_editor.list_element_blocks()) > 10)
    _click_text(qtbot, script_tab, "Bonjour")
    qtbot.waitUntil(lambda: selection.character_name == "Joe")
    _click_text(qtbot, script_tab, "Bruitage de pas")
    qtbot.waitUntil(lambda: tree.chosen_sound is not None and "pas" in tree.chosen_sound.text)
    assert selection.character_name == "Joe" and selection.dialog_line.text == "Bonjour."
    assert selection.lines == selection.cues

    tree.choose_sound_at_line(selection.sound_cues[0].line_index)  # in the tree
    assert "porte" in selection.lines[0].text
    _select_text(qtbot, script_tab, "Bruitage de porte", "Bruitage de pas")
    qtbot.waitUntil(lambda: len(selection.lines) == 3)
    assert [line.text for line in selection.lines][1] == "Vite !"


def _open_script_with_takes_and_sounds(window, qtbot, tmp_path):
    """The script's text with dialogs (a take each) and two sound lines; the search of the library is a stand-in."""
    script_path = tmp_path / "Mixed.txt"
    lines = [*CHARACTERS_SCRIPT_TEXT.split("\n"), "[Bruitage de porte]", "Lala - Vite !", "[Bruitage de pas]"]
    script_path.write_text("\n".join(lines), encoding="utf-8")
    window.episode_pages.import_script_files([script_path])
    script_tab = window.episode_pages.get_current_script_tab()
    qtbot.waitUntil(lambda: "Joe" in script_tab.state.corrected_script.character_names)
    window.show_episode_tab(SCRIPT_TAB_INDEX)
    page = window.episode_pages.get_current_episode_page()
    recommender = page.sound_design_tab.proposals.recommender
    recommender.are_models_ready = lambda: True
    recommender._search = lambda words, _excluded: LibrarySearch([(f"/sfx/{words[0]}.wav", 0.8)], analysed_count=1)
    rush_path = tmp_path / "take.wav"
    soundfile.write(str(rush_path), numpy.zeros(16000 * 20, dtype="float32"), 16000)
    page.rushes_tab.add_rush_files([rush_path])
    qtbot.waitUntil(lambda: page.rushes_tab.blocks and page.rushes_tab.blocks[0].is_loaded(), timeout=10000)
    dialogs = page.rushes_tab.dialog_linking.dialog_lines
    clips = tuple(SubtitleSegment(row, row + 0.5, dialog.text) for row, dialog in enumerate(dialogs))
    marks = tuple(ClipMarks(ClipLink(dialog.line_index, dialog.text), TakeKind.GOOD) for dialog in dialogs)
    transcript = replace(build_rush_transcript(rush_path, "fr", clips), clip_marks=marks)
    page.rushes_tab.blocks[0].transcript_panel.show_transcript(transcript)
    page.rushes_tab.rushes_changed.emit()
    return page, script_tab


def _list_titles(panel):
    return [section.header_button.text() for section in panel.sections]


@pytest.mark.parametrize("area_key", ["rushes.characters.takes", "sounds.proposals"])
def test_dialogs_and_sounds_selected_in_the_script_are_listed_in_order_in_either_area(
    window, qtbot, tmp_path, area_key
):
    _page, script_tab = _open_script_with_takes_and_sounds(window, qtbot, tmp_path)
    area = _get_area(window, area_key)
    area.dock_on(script_tab.text_area, DropSide.RIGHT)
    _select_text(qtbot, script_tab, "Bruitage de porte", "Bruitage de pas")
    qtbot.waitUntil(lambda: len(area.panel.players) == 3)
    titles = _list_titles(area.panel)
    assert "porte] (1)" in titles[0] and titles[1] == "Takes of Lala: Vite ! (1)" and "pas] (1)" in titles[2]

    _click_text(qtbot, script_tab, "Bonjour")
    qtbot.waitUntil(lambda: _list_titles(area.panel) == ["Takes of Joe: Bonjour. (1)"])


def test_a_choice_made_in_one_area_is_seen_in_the_other_and_its_player_stays(window, qtbot, tmp_path):
    page, _script_tab = _open_script_with_takes_and_sounds(window, qtbot, tmp_path)
    takes, sounds = _get_area(window, "rushes.characters.takes"), _get_area(window, "sounds.proposals")
    page.sound_design_tab.undock()  # the whole page: each area is at its place
    window.show_episode_tab(RUSHES_TAB_INDEX)
    page.rushes_section.show_tab(CHARACTERS_TAB_INDEX)
    selection = page.selection
    selection.choose_lines((selection.dialog_lines[-1],), (selection.sound_cues[0],))
    qtbot.waitUntil(lambda: len(takes.panel.players) == len(sounds.panel.players) == 2)
    (takes_sound, _takes_clip), (sounds_sound, sounds_clip) = takes.panel.players, sounds.panel.players

    takes_sound.to_use_check_box.setChecked(False)
    assert not sounds_sound.to_use_check_box.isChecked() and sounds.panel.players[0] is sounds_sound
    sounds_clip.kind_buttons.button(1).click()
    chosen_kind = sounds_clip.get_chosen_kind()
    qtbot.waitUntil(lambda: takes.panel.players[1].get_chosen_kind() == chosen_kind)
    assert sounds.panel.players[1] is sounds_clip  # where the edit was made: not built again
    assert sounds_clip.match_label.text().startswith("Match: 100 %") and takes_sound.match_label.text() == "Match: 80 %"


def test_only_a_sound_line_takes_dropped_sounds(window, qtbot, tmp_path):
    page, _script_tab = _open_script_with_takes_and_sounds(window, qtbot, tmp_path)
    area = _get_area(window, "sounds.proposals")
    window.show_episode_tab(SOUND_DESIGN_TAB_INDEX)

    def list_drop_takers():
        return [part for part in area.findChildren(QWidget) if part.acceptDrops()]

    assert list_drop_takers() == []  # nothing chosen
    page.selection.choose_lines((page.selection.dialog_lines[-1],), ())
    qtbot.waitUntil(lambda: len(area.panel.players) == 1)
    assert list_drop_takers() == []  # a dialog: its takes are not sounds of the library
    page.selection.choose_lines((page.selection.dialog_lines[-1],), (page.selection.sound_cues[0],))
    qtbot.waitUntil(lambda: len(area.panel.players) == 2)
    [sound_section] = [section for section in area.panel.sections if section.line in page.selection.sound_cues]
    assert list_drop_takers() == [sound_section]


def test_the_button_of_sound_design_opens_the_sound_library(window):
    window.episode_pages.get_current_episode_page().sound_design_tab.sound_library_button.click()
    assert window.sound_library_window.isVisible()


def test_the_lines_shown_stay_while_the_script_is_edited_above_them(window, qtbot, tmp_path):
    _page, script_tab = _open_script_with_takes_and_sounds(window, qtbot, tmp_path)
    area = _get_area(window, "rushes.characters.takes")
    area.dock_on(script_tab.text_area, DropSide.RIGHT)
    typing_cursor = QTextCursor(script_tab.script_editor.document().find("SEQUENCE").block())
    typing_cursor.insertText("Un ")  # edited once: its lines are the editor's from now on
    script_tab.script_editor.flush_pending_change()
    _select_text(qtbot, script_tab, "Bruitage de porte", "Vite")
    qtbot.waitUntil(lambda: len(area.panel.players) == 2)
    sound_player = area.panel.players[0]
    typing_cursor.insertText("Avant")
    typing_cursor.insertBlock()
    script_tab.script_editor.flush_pending_change()
    assert area.panel.players[0] is sound_player and len(area.panel.sections) == 2


def _show_rush_characters(window):
    window.show_episode_tab(RUSHES_TAB_INDEX)
    window.episode_pages.get_current_episode_page().rushes_section.show_tab(CHARACTERS_TAB_INDEX)


def _show_sound_design(window):
    window.show_episode_tab(SOUND_DESIGN_TAB_INDEX)


@pytest.mark.parametrize("is_undocked_in_rushes", [True, False])
def test_takes_and_sounds_undocked_in_a_feature_is_undocked_everywhere_and_back_everywhere(
    window, qtbot, is_undocked_in_rushes
):
    takes, sounds = _get_area(window, "rushes.characters.takes"), _get_area(window, "sounds.proposals")
    pages = [(_show_rush_characters, takes), (_show_sound_design, sounds)]
    (show_first, away), (show_other, twin) = pages if is_undocked_in_rushes else reversed(pages)
    show_first(window)
    away.undock()
    show_other(window)
    assert away.isVisible() and not twin.isVisible() and twin.home.strip_button.isVisible()
    show_first(window)
    assert away.home.strip_button.isVisible()

    away.window().close()
    qtbot.waitUntil(lambda: away.window() is window and away.isVisible())
    show_other(window)
    assert twin.window() is window and twin.isVisible() and not twin.home.strip_button.isVisible()

    show_first(window)
    away.undock()
    show_other(window)
    twin.home.strip_button.click()  # put back from the other tab
    assert twin.isVisible() and not away.is_away()
    show_first(window)
    assert away.isVisible()


def test_takes_and_sounds_docked_in_the_script_leaves_both_tabs(window, qtbot, tmp_path):
    script_tab = _open_script(window, qtbot, tmp_path)
    takes, sounds = _get_area(window, "rushes.characters.takes"), _get_area(window, "sounds.proposals")
    takes.dock_on(script_tab.text_area, DropSide.RIGHT)
    _show_sound_design(window)
    assert not sounds.isVisible() and sounds.home.strip_button.isVisible()
    takes.put_back()
    assert sounds.isVisible()


def test_takes_and_sounds_stays_undocked_once_at_the_next_launch_and_in_the_next_episode(qtbot):
    window = _open_window(qtbot)
    _get_area(window, "sounds.proposals").undock()
    window.docking.save()
    reopened = _open_window(qtbot)
    for _episode in range(2):
        _show_rush_characters(reopened)
        assert _get_area(reopened, "sounds.proposals").isVisible()
        assert not _get_area(reopened, "rushes.characters.takes").isVisible()
        reopened.episode_pages.add_new_episode()
    reopened.docking.put_everything_back()
    _show_rush_characters(reopened)
    assert _get_area(reopened, "rushes.characters.takes").isVisible()


def _find_action(menu, text):
    return next(action for action in menu.actions() if action.text() == text)


def test_an_area_moves_by_its_menu_as_by_a_drag(window):
    player, tree = _get_area(window, PLAYER), _get_area(window, "tree")
    area_menu = build_area_move_menu(player, window, can_undock=True, can_put_back=False)

    move_menu = _find_action(area_menu, "Move to").menu()
    _find_action(_find_action(move_menu, "Project tree").menu(), "Below it").trigger()

    assert tree.home.isAncestorOf(player) and player.is_away()
    assert not _find_action(area_menu, "Put back at its initial place").isEnabled()


def test_the_bar_buttons_are_reached_by_tab_but_not_taken_by_a_click(window):
    title_bar = _get_area(window, PLAYER).title_bar
    for button in (title_bar.undock_button, title_bar.put_back_button):
        assert button.focusPolicy() == Qt.FocusPolicy.TabFocus
