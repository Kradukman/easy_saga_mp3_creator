"""The places choices of Before and Settings: Add, the layout and its routing; "Ask when generating" until chosen."""

from easy_saga.core.episode.montage.montage_model import MontagePlace, OneTrackRouting, PlacesLayout
from easy_saga.core.episode.montage.script_places import PlaceLines
from easy_saga.ui.common.montage_places_choices import MontagePlacesChoices, build_places_options
from easy_saga.ui.common.montage_settings import read_one_track_routing, save_is_places_added, save_places_layout

PLACES = (MontagePlace("taverne", "Taverne"),)
PLACE_LINES = PlaceLines({1: "taverne"})


def _build_choices(qtbot) -> MontagePlacesChoices:
    places_choices = MontagePlacesChoices()
    qtbot.addWidget(places_choices)
    return places_choices


def _items(combo) -> list[str]:
    return [combo.itemText(index) for index in range(combo.count())]


def test_a_choice_never_made_says_it_will_be_asked_and_shows_only_the_layouts_routing(qtbot):
    places_choices = _build_choices(qtbot)

    assert places_choices.add_check_box.isChecked()
    assert _items(places_choices.layout_combo)[0] == "Ask when generating"
    assert places_choices.one_track_combo.isHidden() and places_choices.track_combo.isHidden()

    places_choices.layout_combo.setCurrentIndex(places_choices.layout_combo.findData(PlacesLayout.ONE_TRACK))
    places_choices.layout_combo.activated.emit(places_choices.layout_combo.currentIndex())

    assert "Ask when generating" not in _items(places_choices.layout_combo)  # chosen: remembered
    assert not places_choices.one_track_combo.isHidden() and places_choices.track_combo.isHidden()
    places_choices.one_track_combo.setCurrentIndex(places_choices.one_track_combo.findData(OneTrackRouting.SEND))
    places_choices.one_track_combo.activated.emit(places_choices.one_track_combo.currentIndex())
    assert read_one_track_routing() == OneTrackRouting.SEND


def test_the_montage_gets_the_places_only_when_added_and_the_script_has_some(qtbot):
    options = build_places_options(PLACES, PLACE_LINES)
    assert options.layout == PlacesLayout.TRACK_PER_PLACE  # never chosen: the first one, until Generate asks
    save_places_layout(PlacesLayout.ONE_TRACK)
    assert build_places_options(PLACES, PLACE_LINES).layout == PlacesLayout.ONE_TRACK

    assert build_places_options((), PLACE_LINES) is None
    save_is_places_added(False)
    assert build_places_options(PLACES, PLACE_LINES) is None


def test_a_folder_layout_shows_the_routing_of_its_track_layout(qtbot):
    places_choices = _build_choices(qtbot)

    save_places_layout(PlacesLayout.ONE_FOLDER)
    places_choices.show_saved_choices()
    assert not places_choices.one_track_combo.isHidden() and places_choices.track_combo.isHidden()

    save_places_layout(PlacesLayout.FOLDER_PER_PLACE)
    places_choices.show_saved_choices()
    assert places_choices.one_track_combo.isHidden() and not places_choices.track_combo.isHidden()
    assert places_choices.layout_combo.count() == len(PlacesLayout)
