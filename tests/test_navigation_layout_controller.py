"""The project tree's layout: which elements are tabs, list buttons or tree nodes, moved by right-click, drag or
the Customize dialog."""

from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication

from easy_saga.ui.common.navigation_element_drag import build_element_mime_data, build_list_key, build_section_key
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
    RUSHES_SECTION_KEY,
    SCENES_ELEMENT_KEY,
    NavigationLayout,
    Placement,
    build_episode_element_page_key,
    build_scene_page_key,
    load_navigation_layout,
)
from main_window_fixtures import (
    _build_window,
    _import_two_episodes,
)


def test_tree_nodes_show_the_episode_section_list_and_scene(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)
    first_episode_id = window.episode_pages.get_script_tab(0).get_episode().episode_id
    layout = (
        NavigationLayout()
        .with_placement(RUSHES_SECTION_KEY, Placement.TREE)
        .with_placement(build_list_key("dialog"), Placement.TREE)
    )

    window.apply_navigation_layout(layout)

    first_page = window.episode_pages.get_episode_page(0)
    assert first_page.section_tab_bar.count() == 4  # Script, Sound design, Montage, Finish
    assert first_page.script_tab.view_selector.view_buttons["dialog"].isHidden()
    window.show_page(build_episode_element_page_key(first_episode_id, RUSHES_SECTION_KEY))
    assert first_page.section_pages.currentWidget() is first_page.rushes_section
    window.show_page(build_episode_element_page_key(first_episode_id, build_list_key("dialog")))
    assert first_page.section_pages.currentWidget() is first_page.script_tab
    assert first_page.script_tab.view_pages.currentWidget() is first_page.script_tab.occurrence_page
    window.show_page(build_scene_page_key(first_episode_id, 2))
    assert first_page.script_tab.view_pages.currentWidget() is first_page.script_tab.script_editor
    assert load_navigation_layout() == layout  # remembered for the next launch


def test_scenes_appear_in_the_tree_when_asked(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    script_path = tmp_path / "Chapitres.txt"
    script_path.write_text(
        "\n".join(["SEQUENCE 01", "NELI -- Ici.", "JOE -- Oui.", "SEQUENCE 02", "NELI -- Vite."]), encoding="utf-8"
    )
    window.episode_pages.import_script_files([script_path])
    script_tab = window.episode_pages.get_current_script_tab()
    qtbot.waitUntil(lambda: len(script_tab.list_scenes()) == 2)
    episode_id = script_tab.get_episode().episode_id

    window.apply_navigation_layout(NavigationLayout().with_placement(SCENES_ELEMENT_KEY, Placement.TREE))

    assert window.sidebar.find_item(build_scene_page_key(episode_id, 0)).text() == "SEQUENCE 01"
    assert window.sidebar.find_item(build_scene_page_key(episode_id, 3)).text() == "SEQUENCE 02"


def _find_menu_action(menu, text: str):
    return next((action for action in menu.actions() if action.text() == text), None)


def test_right_click_a_tab_or_list_button_moves_it_to_the_tree(qtbot):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()

    rushes_menu = episode_page.build_tab_menu(1)
    _find_menu_action(rushes_menu, "Move to tree").trigger()
    assert window.navigation_layout.is_in(RUSHES_SECTION_KEY, Placement.TREE)
    assert episode_page.section_tab_bar.count() == 4  # the other sections
    assert _find_menu_action(episode_page.build_tab_menu(0), "Hide") is None  # the script cannot be hidden

    dialog_menu = episode_page.script_tab.view_selector.build_button_menu("dialog")
    _find_menu_action(dialog_menu, "Hide").trigger()
    assert window.navigation_layout.is_in(build_list_key("dialog"), Placement.HIDDEN)
    assert episode_page.script_tab.view_selector.view_buttons["dialog"].isHidden()


def test_customize_tree_dialog_applies_saves_and_resets(qtbot):
    window = _build_window(qtbot)
    dialog = window.navigation.layout_dialog
    window.menus.customize_tree_action.trigger()
    assert dialog.isVisible()

    actors_combo = dialog.placement_combos[ACTORS_PAGE_KEY]
    actors_combo.setCurrentIndex(actors_combo.findData(Placement.HIDDEN.value))
    actors_combo.activated.emit(actors_combo.currentIndex())

    assert window.sidebar.find_item(ACTORS_PAGE_KEY) is None
    assert load_navigation_layout().is_in(ACTORS_PAGE_KEY, Placement.HIDDEN)
    dialog.reset_button.click()
    assert window.navigation_layout == NavigationLayout()
    assert actors_combo.currentData() == Placement.TREE.value
    dialog.close()


def _drop_element(target_widget, element_key: str) -> None:
    """Drop a dragged tree element / tab on a widget, as Qt would after a drag: the tree handles drops itself, the
    pages and buttons through their drop watcher (an event filter)."""
    mime_data = build_element_mime_data(element_key)
    drop_position = QPointF(5, 5)
    drag_events = (
        QDragEnterEvent(
            drop_position,
            Qt.DropAction.MoveAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        ),
        QDropEvent(
            drop_position,
            Qt.DropAction.MoveAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        ),
    )
    if hasattr(target_widget, "viewport"):  # the tree
        target_widget.dragEnterEvent(drag_events[0])
        target_widget.dropEvent(drag_events[1])
        return
    for drag_event in drag_events:
        QApplication.sendEvent(target_widget, drag_event)


def test_drag_a_tab_to_the_tree_and_dock_it_back(qtbot):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()
    view_selector = episode_page.script_tab.view_selector

    _drop_element(window.sidebar, build_section_key("rushes"))  # the Rushes tab dropped on the tree
    assert window.navigation_layout.is_in(RUSHES_SECTION_KEY, Placement.TREE)
    assert episode_page.section_tab_bar.count() == 4  # the other sections
    _drop_element(episode_page, build_section_key("rushes"))  # the Rushes node dropped on the page
    assert window.navigation_layout.is_in(RUSHES_SECTION_KEY, Placement.TAB)

    _drop_element(window.sidebar, build_list_key("dialog"))
    assert view_selector.view_buttons["dialog"].isHidden()
    _drop_element(view_selector, build_list_key("dialog"))
    assert not view_selector.view_buttons["dialog"].isHidden()
    _drop_element(view_selector, build_section_key("rushes"))  # a section is not a list: refused
    assert window.navigation_layout == NavigationLayout()
