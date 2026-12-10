"""Ongoing ▸ Move the places' automation: after the user moved clips, each place's container (and its send) switches
where its dialogs are now."""

from easy_saga.core.episode.montage.montage_model import PlacesLayout
from easy_saga.core.episode.montage.place_automation import (
    has_place_containers,
    move_place_automation,
    read_bypass_points,
)
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project, write_reaper_project_text
from place_fixtures import SCRIPT, SCRIPT_PLACES, generate_places_project, swap_the_clips


def _track_text(project_text: str, track_name: str) -> str:
    start = project_text.index(f'NAME "{track_name}"')
    return project_text[start : project_text.find("<TRACK", start)]


def test_each_places_bypass_and_send_follow_its_dialogs_new_place():
    project = read_reaper_project(swap_the_clips(generate_places_project()))
    assert has_place_containers(project, SCRIPT_PLACES)

    move = move_place_automation(project, SCRIPT)

    assert (move.moved_place_names, move.missing_place_names) == (("Taverne", "Forêt"), ())
    moved_text = write_reaper_project_text(move.project)
    taverne = _track_text(moved_text, "Taverne")
    assert "PT 0.00000000 1 1\n" in taverne and "PT 3.00000000 0 1\n" in taverne  # bypassed until its dialog, at 3 s
    assert "PT 0.00000000 0 1\n" in _track_text(moved_text, "Forêt")  # Forêt plays from the start now
    assert "PT 5.00000000 1 1\n" in taverne  # bypassed again after its dialog (the last one, ending at 5 s)
    assert taverne.count("PT ") == 6  # its bypass and its send's volume: 0 s, 3 s, 5 s each
    assert "PT 3.00000000 1 1\n" in taverne and "PT 5.00000000 0 1\n" in taverne  # the send heard from 3 to 5 s


def test_one_track_for_every_place_moves_each_container_and_keeps_the_rest():
    original = swap_the_clips(generate_places_project(PlacesLayout.ONE_TRACK))

    moved_text = write_reaper_project_text(move_place_automation(read_reaper_project(original), SCRIPT).project)

    places_track = _track_text(moved_text, "Places")
    assert places_track.count("<PARMENV 0:bypass") == 2
    assert moved_text.count("\n") == original.count("\n")  # only points replaced, nothing added or lost


def test_a_container_without_automation_gets_one_and_a_place_without_container_is_said():
    project_text = generate_places_project().replace('Container "Forêt"', 'Container "Reverb"')
    without_envelope = project_text.replace('<PARMENV 0:bypass 0 1 0.5 "Bypass / Taverne"', "<OLDENV")

    move = move_place_automation(read_reaper_project(without_envelope), SCRIPT)

    assert move.missing_place_names == ("Forêt",)
    assert '<PARMENV 0:bypass 0 1 0.5 "Bypass / Taverne"' in write_reaper_project_text(move.project)


def test_an_effects_bypass_points_are_read_none_without_automation():
    lines = [
        "<TRACK",
        "  <FXCHAIN",
        '    <CONTAINER Container "Taverne"',
        "    >",
        '    <PARMENV 0:bypass 0 1 0.5 "Bypass / Taverne"',
        "      PT 0 0 1",
        "      PT 2.5 1 1",
        "    >",
        "    WAK 0 0",
        "    <JS volume",
        "    >",
        "    WAK 0 0",
        "  >",
        ">",
    ]

    assert read_bypass_points(lines, 2) == [(0.0, 0.0), (2.5, 1.0)]
    assert read_bypass_points(lines, 9) == []


def test_a_folder_per_place_moves_like_a_track_per_place():
    project = read_reaper_project(swap_the_clips(generate_places_project(PlacesLayout.FOLDER_PER_PLACE)))

    move = move_place_automation(project, SCRIPT)

    assert move.moved_place_names == ("Taverne", "Forêt")
    taverne = _track_text(write_reaper_project_text(move.project), "Taverne")  # the folder, before its ambiance
    assert "PT 3.00000000 0 1\n" in taverne and "PT 5.00000000 0 1\n" in taverne  # its bypass and its send moved
