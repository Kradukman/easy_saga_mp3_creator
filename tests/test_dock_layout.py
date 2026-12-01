"""Where the areas are: merging, docking elsewhere, going home, saving."""

import pytest

from easy_saga.ui.common.docking.dock_layout import DockLayout, DropSide, Leaf, Split, Tabs, build_home_key

TABLE, PLAYER, LINES, SCENES = "rushes.takes.table", "rushes.takes.player", "script.characters.lines", "script.scenes"
KNOWN = {"tree", "script", "rushes", "rushes.takes", "script.characters", TABLE, PLAYER, LINES, SCENES}


def test_every_area_starts_at_home():
    layout = DockLayout()
    assert layout.get_host_key(TABLE) == build_home_key(TABLE)
    assert layout.get_shown_tree(build_home_key(TABLE)) == Leaf(TABLE)
    assert layout.list_away_keys() == [] and layout.list_window_keys() == []


def test_two_undocked_areas_merge_in_one_window_and_come_out_again():
    layout = DockLayout()
    first_window, second_window = layout.open_window(TABLE), layout.open_window(PLAYER)
    layout.geometries[second_window] = "somewhere"
    assert layout.place(PLAYER, TABLE, DropSide.BELOW)
    assert layout.trees == {first_window: Split(False, (Leaf(TABLE), Leaf(PLAYER)))}
    assert layout.geometries == {}  # the emptied window is forgotten
    layout.open_window(PLAYER)
    assert layout.get_tree(first_window) == Leaf(TABLE)
    assert len(layout.list_window_keys()) == 2


def test_closing_a_merged_window_sends_every_area_home():
    layout = DockLayout()
    window_key = layout.open_window(TABLE)
    layout.place(PLAYER, TABLE, DropSide.TAB)
    layout.close_window(window_key)
    assert layout.trees == {} and layout.list_away_keys() == []


def test_docked_in_another_feature_then_back():
    layout = DockLayout()
    assert layout.place(PLAYER, LINES, DropSide.RIGHT)
    lines_home = build_home_key(LINES)
    assert layout.get_shown_tree(lines_home) == Split(True, (Leaf(LINES), Leaf(PLAYER)))
    assert layout.get_shown_tree(build_home_key(PLAYER)) is None
    layout.send_home(PLAYER)
    assert layout.trees == {}


@pytest.mark.parametrize(
    ("side", "expected"),
    [
        (DropSide.LEFT, Split(True, (Leaf(PLAYER), Leaf(TABLE)))),
        (DropSide.RIGHT, Split(True, (Leaf(TABLE), Leaf(PLAYER)))),
        (DropSide.ABOVE, Split(False, (Leaf(PLAYER), Leaf(TABLE)))),
        (DropSide.BELOW, Split(False, (Leaf(TABLE), Leaf(PLAYER)))),
        (DropSide.TAB, Tabs((Leaf(TABLE), Leaf(PLAYER)), 1)),
    ],
)
def test_each_side(side, expected):
    layout = DockLayout()
    window_key = layout.open_window(TABLE)
    layout.place(PLAYER, TABLE, side)
    assert layout.get_tree(window_key) == expected


def test_a_third_area_joins_the_row_and_shares_its_neighbor_place():
    layout = DockLayout({"window:1": Split(True, (Leaf(TABLE), Leaf(PLAYER)), (100, 60))})
    layout.place(SCENES, TABLE, DropSide.RIGHT)
    assert layout.get_tree("window:1") == Split(True, (Leaf(TABLE), Leaf(SCENES), Leaf(PLAYER)), (50, 50, 60))


def test_a_tab_joins_the_tabs_and_a_side_goes_beside_them():
    layout = DockLayout({"window:1": Tabs((Leaf(TABLE), Leaf(PLAYER)), 0)})
    layout.place(SCENES, TABLE, DropSide.TAB)
    tabs = Tabs((Leaf(TABLE), Leaf(SCENES), Leaf(PLAYER)), 1)
    assert layout.get_tree("window:1") == tabs
    layout.place(LINES, TABLE, DropSide.LEFT)
    assert layout.get_tree("window:1") == Split(True, (Leaf(LINES), tabs))


def test_the_guests_stay_when_the_home_area_leaves_and_it_comes_back_to_the_same_place():
    layout = DockLayout()
    layout.place(PLAYER, LINES, DropSide.RIGHT)
    layout.open_window(LINES)
    assert layout.get_shown_tree(build_home_key(LINES)) == Leaf(PLAYER)
    layout.send_home(LINES)
    assert layout.get_shown_tree(build_home_key(LINES)) == Split(True, (Leaf(LINES), Leaf(PLAYER)))


def test_dropped_on_a_guest_of_its_own_home_it_only_goes_home():
    layout = DockLayout()
    layout.place(PLAYER, LINES, DropSide.RIGHT)
    layout.open_window(LINES)
    assert layout.place(LINES, PLAYER, DropSide.ABOVE)
    assert layout.get_tree(build_home_key(LINES)) == Split(True, (Leaf(LINES), Leaf(PLAYER)))
    assert layout.list_away_keys() == [PLAYER]


def test_an_area_never_goes_inside_itself():
    layout = DockLayout()
    assert not layout.place(TABLE, TABLE, DropSide.LEFT)
    assert not layout.place("rushes", TABLE, DropSide.LEFT)
    layout.place(SCENES, TABLE, DropSide.LEFT)
    assert not layout.place("rushes", SCENES, DropSide.LEFT)  # the scenes are inside Rushes now
    # Takes undocked: Rushes still cannot go in it, or Takes could not come back inside Rushes.
    layout.open_window("rushes.takes")
    assert not layout.place("rushes", TABLE, DropSide.LEFT)
    assert layout.place("rushes", "rushes.takes", DropSide.LEFT)  # beside it, in its window


def test_no_loop_through_two_features():
    layout = DockLayout()
    assert layout.place("script", TABLE, DropSide.RIGHT)  # the script inside Rushes
    assert not layout.place("rushes", SCENES, DropSide.RIGHT)  # then Rushes not inside the script
    assert not layout.place("rushes", LINES, DropSide.TAB)


def test_areas_that_do_not_exist_yet_are_not_shown():
    layout = DockLayout()
    window_key = layout.open_window(TABLE)
    layout.place("tree", TABLE, DropSide.LEFT)
    assert layout.restricted_to({"tree"}).trees == {window_key: Leaf("tree")}
    layout.place(SCENES, LINES, DropSide.LEFT)
    without_lines = layout.restricted_to({SCENES})  # its place does not exist: at home meanwhile
    assert without_lines.trees == {} and not without_lines.is_away(SCENES)
    assert layout.is_away(SCENES)  # the layout itself is unchanged


def test_saved_and_read_again():
    layout = DockLayout()
    window_key = layout.open_window(TABLE)
    layout.place(SCENES, TABLE, DropSide.BELOW)
    layout.place(PLAYER, LINES, DropSide.TAB)
    layout.geometries[window_key] = "geometry"
    assert DockLayout.from_json(layout.to_json(), KNOWN) == layout


@pytest.mark.parametrize("text", ["", "{", "[]", "null", '{"trees": {"window:1": {"tabs": [], "current": 0}}}'])
def test_an_unreadable_layout_is_an_empty_one(text):
    assert DockLayout.from_json(text, KNOWN) == DockLayout()


def test_what_the_app_no_longer_has_is_dropped():
    layout = DockLayout()
    layout.open_window("old.area")
    layout.open_window(TABLE)
    layout.place("other.old.area", TABLE, DropSide.LEFT)
    layout.place(SCENES, "old.home", DropSide.LEFT)
    restored = DockLayout.from_json(layout.to_json(), KNOWN)
    assert restored.trees == {"window:2": Leaf(TABLE)}


def test_a_saved_loop_or_an_area_placed_twice_is_refused():
    layout = DockLayout(
        {
            build_home_key(TABLE): Split(True, (Leaf(TABLE), Leaf("rushes"))),
            "window:1": Leaf(SCENES),
            "window:2": Split(True, (Leaf(SCENES), Leaf(PLAYER))),
        }
    )
    restored = DockLayout.from_json(layout.to_json(), KNOWN)
    assert restored.trees == {"window:1": Leaf(SCENES), "window:2": Leaf(PLAYER)}
