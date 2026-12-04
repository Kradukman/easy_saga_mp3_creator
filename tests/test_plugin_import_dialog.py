"""Ongoing ▸ Import plugins…: each track with plugins linked to a character or setup (proposed, changeable)."""

from easy_saga.core.episode.montage.reaper_fx_reading import TrackMatch, list_tracks_with_plugins
from easy_saga.core.episode.montage.reaper_project_reading import read_reaper_project
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.ui.episode.montage.plugin_import_dialog import PluginImportDialog
from reaper_fx_fixtures import PROJECT_TEXT

OBIWAN = ProjectCharacter("c1", "Obiwan", recording_setups=(RecordingSetup("s1", "Phone", ("phone",)),))
LUKE = ProjectCharacter("c2", "Luke", recording_setups=(RecordingSetup("s2", "Phone"),))


def _build_dialog(qtbot) -> PluginImportDialog:
    tracks = list_tracks_with_plugins(read_reaper_project(PROJECT_TEXT), (OBIWAN, LUKE))
    dialog = PluginImportDialog(None, "Episode 8.rpp", tracks, (OBIWAN, LUKE), lambda match: "ReaComp")
    qtbot.addWidget(dialog)
    return dialog


def _shown(dialog: PluginImportDialog) -> list[list[str]]:
    return dialog.tracks_table.list_shown_rows()


def test_each_track_with_plugins_is_listed_with_the_link_its_name_proposes(qtbot):
    dialog = _build_dialog(qtbot)

    assert [(row[0].strip(), row[2]) for row in _shown(dialog)] == [
        ("Obiwan", "Obiwan"),
        ("Phone", "Obiwan ▸ Phone"),
        ("Luke Phone", "Luke ▸ Phone"),
        ("Ambiance", "(not imported)"),
    ]
    assert _shown(dialog)[0][1].startswith("ReaEQ (stock - Move to the Back), ReaPitch, AUDelay")
    assert _shown(dialog)[0][1].endswith("1 of another kind, not imported")
    assert _shown(dialog)[0][3] == "ReaComp"  # what the row has in the episode now
    assert dialog.tracks_table.get_source_item(0, 2).font().italic()  # proposed, not chosen
    assert set(dialog.get_chains()) == {("c1", ""), ("c1", "s1"), ("c2", "s2")}


def test_a_link_is_changed_from_the_list_and_not_imported_leaves_a_track_out(qtbot):
    dialog = _build_dialog(qtbot)
    character_column = dialog.tracks_table.columns[2]
    ambiance_row = dialog.tracks_table.rows[3]
    choices = character_column.choices.list_choices(ambiance_row)

    assert [choice.text for choice in choices] == [
        "(not imported)",
        "Obiwan",
        "Obiwan ▸ Phone",
        "Luke",
        "Luke ▸ Phone",
    ]
    character_column.choices.choose(ambiance_row, TrackMatch("c2"))
    character_column.choices.choose(dialog.tracks_table.rows[2], None)

    assert set(dialog.get_chains()) == {("c1", ""), ("c1", "s1"), ("c2", "")}
    assert not dialog.tracks_table.get_source_item(3, 2).font().italic()  # chosen by the user


def test_two_tracks_on_one_row_the_first_is_used_and_said(qtbot):
    dialog = _build_dialog(qtbot)
    obiwan_track = dialog.tracks_table.rows[0].track

    dialog.choose_match(dialog.tracks_table.rows[3].track.track_index, TrackMatch("c1"))  # Ambiance → Obiwan too

    assert dialog.get_chains()[("c1", "")] == obiwan_track.plugins
    assert (
        not dialog.duplicates_label.isHidden()
        and "Obiwan: Obiwan is used, not Ambiance" in dialog.duplicates_label.text()
    )
