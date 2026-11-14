"""Tests for the navigation sidebar: project pages, episodes, rename, reorder."""

from easy_saga.ui.navigation.navigation_sidebar import (
    ACTORS_PAGE_KEY,
    CHARACTERS_PAGE_KEY,
    NavigationSidebar,
    build_episode_page_key,
)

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
        rows += [tree_model.index(episode_row, 0, child_index).data() for episode_row in range(tree_model.rowCount(child_index))]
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
    assert CHARACTERS_PAGE_KEY not in requested_pages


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
