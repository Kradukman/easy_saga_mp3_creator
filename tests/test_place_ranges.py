"""When each place is heard: the place of each dialog (last place line in its scene), joined in time order."""

from easy_saga.core.episode.montage.place_ranges import (
    PlacedSlot,
    PlaceRange,
    PlaceWindow,
    build_place_ranges,
    cut_place_ranges,
    find_place_of_line,
)
from easy_saga.core.episode.montage.script_places import PlaceLines

# Lines: 0 scene 1, 1 Taverne, 2-4 dialogs, 5 Forêt, 6-7 dialogs, 8 scene 2 (no place), 9 dialog, 10 Taverne, 11 dialog.
PLACE_LINES = PlaceLines({1: "taverne", 5: "foret", 10: "taverne"}, (0, 8))


def test_a_line_is_in_the_last_place_before_it_in_its_scene():
    assert find_place_of_line(3, PLACE_LINES) == "taverne"
    assert find_place_of_line(7, PLACE_LINES) == "foret"
    assert find_place_of_line(9, PLACE_LINES) is None  # a scene starts with no place
    assert find_place_of_line(11, PLACE_LINES) == "taverne"


def test_a_place_lasts_from_its_first_dialog_to_the_next_dialog_elsewhere():
    slots = [
        PlacedSlot(2, 0.0, 2.0),
        PlacedSlot(4, 2.5, 4.0),
        PlacedSlot(6, 4.5, 6.0),
        PlacedSlot(9, 6.5, 8.0),
        PlacedSlot(11, 8.5, 10.0),
    ]

    assert build_place_ranges(slots, PLACE_LINES) == [
        PlaceRange("taverne", 0.0, 4.5),  # the silence before Forêt's first dialog stays in the Taverne
        PlaceRange("foret", 4.5, 6.5),
        PlaceRange("taverne", 8.5, 10.0),  # the last place ends with its last dialog
    ]


def test_dialogs_moved_out_of_the_scripts_order_are_taken_in_time_order():
    slots = [PlacedSlot(6, 0.0, 2.0), PlacedSlot(2, 3.0, 5.0)]  # Forêt's dialog moved first in the edit

    assert build_place_ranges(slots, PLACE_LINES) == [PlaceRange("foret", 0.0, 3.0), PlaceRange("taverne", 3.0, 5.0)]


def test_a_window_is_cut_out_of_the_other_places_only():
    ranges = [PlaceRange("taverne", 0.0, 10.0), PlaceRange("foret", 10.0, 20.0)]

    assert cut_place_ranges(ranges, [PlaceWindow("taverne", 12.0, 15.0)]) == [
        PlaceRange("taverne", 0.0, 10.0),  # its own place
        PlaceRange("foret", 10.0, 12.0),  # split around it
        PlaceRange("foret", 15.0, 20.0),
    ]
    assert cut_place_ranges(ranges, [PlaceWindow("", 0.0, 15.0)]) == [PlaceRange("foret", 15.0, 20.0)]  # every place
