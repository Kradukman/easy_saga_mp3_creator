"""Tests for the navigation layout: placements of the tree elements, saving, page keys."""

import pytest

from easy_saga.ui.common.navigation_element_drag import build_list_key
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
    CHARACTERS_PAGE_KEY,
    DEFAULT_NAVIGATION_LAYOUT,
    PROJECT_LEVEL,
    RUSHES_SECTION_KEY,
    SCENES_ELEMENT_KEY,
    SCRIPT_LEVEL,
    SCRIPT_SECTION_KEY,
    NavigationLayout,
    Placement,
    build_episode_element_page_key,
    build_episode_page_key,
    build_scene_page_key,
    get_episode_id,
    get_list_view_key,
    parse_episode_page_key,
)


def test_default_layout_is_the_current_window():
    assert DEFAULT_NAVIGATION_LAYOUT.list_keys_in(Placement.TREE, PROJECT_LEVEL) == [
        CHARACTERS_PAGE_KEY,
        ACTORS_PAGE_KEY,
    ]
    assert DEFAULT_NAVIGATION_LAYOUT.is_in(SCRIPT_SECTION_KEY, Placement.TAB)
    assert DEFAULT_NAVIGATION_LAYOUT.is_in(SCENES_ELEMENT_KEY, Placement.HIDDEN)
    assert DEFAULT_NAVIGATION_LAYOUT.is_in(build_list_key("dialog"), Placement.TAB)
    assert build_list_key("script") not in DEFAULT_NAVIGATION_LAYOUT.list_keys_in(Placement.TAB, SCRIPT_LEVEL)


def test_moving_an_element_gives_a_new_layout_and_refuses_what_is_not_allowed():
    layout = DEFAULT_NAVIGATION_LAYOUT.with_placement(ACTORS_PAGE_KEY, Placement.HIDDEN)

    assert layout.is_in(ACTORS_PAGE_KEY, Placement.HIDDEN)
    assert DEFAULT_NAVIGATION_LAYOUT.is_in(ACTORS_PAGE_KEY, Placement.TREE)  # unchanged
    with pytest.raises(ValueError):
        layout.with_placement(SCRIPT_SECTION_KEY, Placement.HIDDEN)  # the script can move, not disappear
    with pytest.raises(ValueError):
        layout.with_placement(ACTORS_PAGE_KEY, Placement.TAB)


def test_layout_survives_json_and_bad_json_gives_the_default():
    layout = (
        DEFAULT_NAVIGATION_LAYOUT.with_placement(RUSHES_SECTION_KEY, Placement.TREE)
        .with_placement(SCENES_ELEMENT_KEY, Placement.TREE)
        .with_placement(build_list_key("dialog"), Placement.HIDDEN)
    )

    assert NavigationLayout.from_json(layout.to_json()) == layout
    assert NavigationLayout.from_json("not json") == DEFAULT_NAVIGATION_LAYOUT
    assert (
        NavigationLayout.from_json('{"project_actors": "tab", "unknown": "tree", "scenes": 3}')
        == DEFAULT_NAVIGATION_LAYOUT
    )


def test_page_keys_of_episode_nodes():
    rushes_key = build_episode_element_page_key("ep_1", RUSHES_SECTION_KEY)
    scene_key = build_scene_page_key("ep_1", 12)

    assert (
        get_episode_id(rushes_key)
        == get_episode_id(scene_key)
        == get_episode_id(build_episode_page_key("ep_1"))
        == "ep_1"
    )
    assert parse_episode_page_key(build_episode_page_key("ep_1")) == ("ep_1", "", None)
    assert parse_episode_page_key(rushes_key) == ("ep_1", RUSHES_SECTION_KEY, None)
    assert parse_episode_page_key(scene_key) == ("ep_1", SCENES_ELEMENT_KEY, 12)
    assert parse_episode_page_key(CHARACTERS_PAGE_KEY) is None
    assert get_list_view_key(build_list_key("sound_design")) == "sound_design"
    assert get_list_view_key(RUSHES_SECTION_KEY) is None


def test_a_layout_saved_with_the_old_chapter_keys_still_loads():
    saved_layout = NavigationLayout.from_json('{"chapters": "tree", "list:chapter": "hidden"}')

    assert saved_layout.is_in(SCENES_ELEMENT_KEY, Placement.TREE)
    assert saved_layout.is_in(build_list_key("scene"), Placement.HIDDEN)
