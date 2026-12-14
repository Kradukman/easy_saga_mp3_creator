"""Tests for the navigation sidebar: project pages, episodes, rename, reorder, tree layout."""

from PySide6.QtCore import Qt

from easy_saga.ui.common.navigation_element_drag import build_list_key
from easy_saga.ui.navigation import navigation_sidebar as navigation_sidebar_module
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
    RUSHES_SECTION_KEY,
    SCENES_ELEMENT_KEY,
    SCRIPT_SECTION_KEY,
    NavigationLayout,
    Placement,
    build_episode_element_page_key,
    build_episode_page_key,
    build_scene_page_key,
)
from easy_saga.ui.navigation.navigation_sidebar import NavigationSidebar

EPISODE_TITLES = [("ep_1", "Episode 1"), ("ep_2", "Episode 2")]


def _build_sidebar(qtbot) -> NavigationSidebar:
    sidebar = NavigationSidebar()
    qtbot.addWidget(sidebar)
    sidebar.set_project("Ma saga", EPISODE_TITLES)
    return sidebar


def _list_rows(sidebar: NavigationSidebar) -> list[str]:
    tree_model = sidebar.model()
    project_index = tree_model.index(0, 0)
    rows = [project_index.data()]
    for row in range(tree_model.rowCount(project_index)):
        child_index = tree_model.index(row, 0, project_index)
        rows.append(child_index.data())
        rows += [
            tree_model.index(episode_row, 0, child_index).data()
            for episode_row in range(tree_model.rowCount(child_index))
        ]
    return rows


def test_the_tree_lists_the_project_pages_then_the_episodes(qtbot):
    sidebar = _build_sidebar(qtbot)

    assert _list_rows(sidebar) == ["Ma saga", "Characters", "Actors", "Episodes", "Episode 1", "Episode 2"]


def test_clicking_a_page_requests_it_and_select_page_does_not(qtbot):
    sidebar = _build_sidebar(qtbot)
    requested_pages = []
    sidebar.page_requested.connect(requested_pages.append)

    sidebar.select_page(build_episode_page_key("ep_2"))
    actors_index = sidebar.model().index(1, 0, sidebar.model().index(0, 0))
    sidebar.setCurrentIndex(actors_index)

    assert requested_pages == [ACTORS_PAGE_KEY]


def test_renaming_an_episode_in_place_is_requested(qtbot):
    sidebar = _build_sidebar(qtbot)
    renamed_episodes = []
    sidebar.episode_renamed.connect(lambda episode_id, title: renamed_episodes.append((episode_id, title)))
    episodes_index = sidebar.model().index(2, 0, sidebar.model().index(0, 0))

    sidebar.model().setData(sidebar.model().index(1, 0, episodes_index), "Le retour")

    assert renamed_episodes == [("ep_2", "Le retour")]


def test_moving_an_episode_sends_the_new_order(qtbot):
    sidebar = _build_sidebar(qtbot)
    orders = []
    sidebar.episodes_reordered.connect(orders.append)
    episodes_item = sidebar.model().itemFromIndex(sidebar.model().index(2, 0, sidebar.model().index(0, 0)))

    moved_row = episodes_item.takeRow(1)
    episodes_item.insertRow(0, moved_row)
    sidebar._emit_episode_order()

    assert orders == [["ep_2", "ep_1"]]


def _list_children(sidebar: NavigationSidebar, page_key: str) -> list[str]:
    parent_item = sidebar.find_item(page_key)
    return [parent_item.child(row).text() for row in range(parent_item.rowCount())]


def test_the_tree_shows_what_the_layout_puts_in_it(qtbot):
    sidebar = _build_sidebar(qtbot)
    sidebar.set_episode_scenes({"ep_1": [("SEQUENCE 01", 0), ("SEQUENCE 02", 7)]})
    layout = (
        NavigationLayout()
        .with_placement(ACTORS_PAGE_KEY, Placement.HIDDEN)
        .with_placement(RUSHES_SECTION_KEY, Placement.TREE)
        .with_placement(SCENES_ELEMENT_KEY, Placement.TREE)
        .with_placement(build_list_key("dialog"), Placement.TREE)
    )

    sidebar.set_layout(layout)

    assert sidebar.find_item(ACTORS_PAGE_KEY) is None
    assert _list_children(sidebar, build_episode_page_key("ep_1")) == ["Rushes", "SEQUENCE 01", "SEQUENCE 02", "Dialog"]
    assert _list_children(sidebar, build_episode_page_key("ep_2")) == ["Rushes", "Dialog"]

    sidebar.set_layout(layout.with_placement(SCRIPT_SECTION_KEY, Placement.TREE))  # scenes and lists go under Script
    script_key = build_episode_element_page_key("ep_1", SCRIPT_SECTION_KEY)
    assert _list_children(sidebar, build_episode_page_key("ep_1")) == ["Script", "Rushes"]
    assert _list_children(sidebar, script_key) == ["SEQUENCE 01", "SEQUENCE 02", "Dialog"]


def test_clicking_a_scene_node_requests_its_page(qtbot):
    sidebar = _build_sidebar(qtbot)
    sidebar.set_episode_scenes({"ep_1": [("SEQUENCE 02", 7)]})
    sidebar.set_layout(NavigationLayout().with_placement(SCENES_ELEMENT_KEY, Placement.TREE))
    requested_pages = []
    sidebar.page_requested.connect(requested_pages.append)

    sidebar.setCurrentIndex(sidebar.find_item(build_scene_page_key("ep_1", 7)).index())

    assert requested_pages == [build_scene_page_key("ep_1", 7)]


def _find_menu_action(menu, text: str):
    for action in menu.actions():
        if action.text() == text:
            return action
        if action.menu() is not None:
            sub_action = _find_menu_action(action.menu(), text)
            if sub_action is not None:
                return sub_action
    return None


def test_right_click_removes_an_element_and_adds_it_back(qtbot):
    sidebar = _build_sidebar(qtbot)
    requested_layouts = []
    sidebar.layout_change_requested.connect(requested_layouts.append)

    actors_menu = sidebar.build_context_menu(sidebar.find_item(ACTORS_PAGE_KEY).index())
    _find_menu_action(actors_menu, "Remove from tree").trigger()
    assert requested_layouts[-1].is_in(ACTORS_PAGE_KEY, Placement.HIDDEN)

    sidebar.set_layout(requested_layouts[-1])
    project_menu = sidebar.build_context_menu(sidebar.tree_model.index(0, 0))
    _find_menu_action(project_menu, "Actors").trigger()  # Add to tree ▸ Actors
    assert requested_layouts[-1] == NavigationLayout()

    episode_menu = sidebar.build_context_menu(sidebar.find_item(build_episode_page_key("ep_1")).index())
    _find_menu_action(episode_menu, "Rushes").trigger()
    assert requested_layouts[-1].is_in(RUSHES_SECTION_KEY, Placement.TREE)
    sidebar.set_layout(requested_layouts[-1])
    rushes_menu = sidebar.build_context_menu(
        sidebar.find_item(build_episode_element_page_key("ep_1", RUSHES_SECTION_KEY)).index()
    )
    assert _find_menu_action(rushes_menu, "Rename") is None  # episode actions are for the episode itself
    _find_menu_action(rushes_menu, "Show as tab").trigger()
    assert requested_layouts[-1].is_in(RUSHES_SECTION_KEY, Placement.TAB)
    _find_menu_action(rushes_menu, "Reset tree").trigger()
    assert requested_layouts[-1] == NavigationLayout()


def test_dragging_a_section_node_starts_an_element_drag(qtbot, monkeypatch):
    sidebar = _build_sidebar(qtbot)
    sidebar.set_layout(NavigationLayout().with_placement(RUSHES_SECTION_KEY, Placement.TREE))
    started_drags = []
    monkeypatch.setattr(navigation_sidebar_module, "start_element_drag", lambda _widget, key: started_drags.append(key))

    sidebar.setCurrentIndex(sidebar.find_item(build_episode_element_page_key("ep_1", RUSHES_SECTION_KEY)).index())
    sidebar.startDrag(Qt.DropAction.MoveAction)

    assert started_drags == [RUSHES_SECTION_KEY]


def test_alt_down_and_move_up_move_an_episode_from_the_keyboard(qtbot):
    sidebar = _build_sidebar(qtbot)
    orders = []
    sidebar.episodes_reordered.connect(orders.append)
    episodes_index = sidebar.model().index(2, 0, sidebar.model().index(0, 0))
    sidebar.setCurrentIndex(sidebar.model().index(0, 0, episodes_index))  # Episode 1

    qtbot.keyClick(sidebar, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    assert orders == [["ep_2", "ep_1"]]
    assert sidebar.currentIndex().data() == "Episode 1"  # still the chosen one, now second

    _find_menu_action(sidebar.build_context_menu(sidebar.currentIndex()), "Move up").trigger()
    assert orders[-1] == ["ep_1", "ep_2"]


def test_the_first_episode_does_not_move_up(qtbot):
    sidebar = _build_sidebar(qtbot)
    orders = []
    sidebar.episodes_reordered.connect(orders.append)
    episodes_index = sidebar.model().index(2, 0, sidebar.model().index(0, 0))

    sidebar.move_episode(sidebar.model().index(0, 0, episodes_index), -1)

    assert orders == []
