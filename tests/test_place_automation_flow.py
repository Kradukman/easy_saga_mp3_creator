"""Ongoing ▸ Add places through the tab: the user's answers asked in turn, a backup first, Cancel writes nothing.
(What the project becomes is tested in test_place_adding; Move the places' automation in test_ongoing_montage_tab.)"""

from easy_saga.core.episode.montage.montage_model import MontageFolder, MontagePlace
from easy_saga.core.episode.montage.place_adding import PlaceTracksChoice, UserAutomationChoice
from easy_saga.core.episode.montage.reaper_project_tidying import REAPER_BACKUPS_FOLDER_NAME
from easy_saga.core.reaper.reaper_fx_chain import ReaperContainer
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project
from easy_saga.ui.episode.montage import place_automation_flow
from easy_saga.ui.episode.montage.montage_tab import MontageInputs
from easy_saga.ui.episode.montage.ongoing_montage_tab import OngoingMontageTab
from easy_saga.ui.episode.montage.place_automation_flow import PlaceMappingDialog
from place_fixtures import DIALOGS, PLACE_LINES, SCRIPT_PLACES, generate_project_without_places

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
USERS_TAVERNE = MontageFolder(
    "Taverne", plugins=(REAEQ,), containers=(ReaperContainer("Echo", (), ((60.0, 0.0), (120.0, 1.0))),)
)


def _open_tab(qtbot, tmp_path, *user_tracks):
    project_path = tmp_path / "Episode 1.rpp"
    project_path.write_text(generate_project_without_places(*user_tracks), encoding="utf-8")
    places = tuple(MontagePlace(place.key, place.name) for place in SCRIPT_PLACES)
    ongoing_tab = OngoingMontageTab(
        lambda: MontageInputs("Episode 1", DIALOGS, (), {}, episode_id="e1", places=places, place_lines=PLACE_LINES)
    )
    qtbot.addWidget(ongoing_tab)
    ongoing_tab.set_project_folder(tmp_path / "saga")
    ongoing_tab.edit_original_radio.setChecked(True)
    ongoing_tab.open_reaper_project(project_path)
    return ongoing_tab, project_path


def _answer(monkeypatch, **answers):
    """The user's answers to the questions of Add places (the routing: the saved one)."""
    monkeypatch.setattr(place_automation_flow, "ask_places_choices", lambda _parent, _layout: True)
    for function_name, answer in answers.items():
        monkeypatch.setattr(place_automation_flow, function_name, lambda *_args, answer=answer: answer)


def test_a_project_without_place_tracks_gets_them_after_a_backup(qtbot, tmp_path, monkeypatch):
    _answer(monkeypatch)
    ongoing_tab, project_path = _open_tab(qtbot, tmp_path)
    assert ongoing_tab.add_places_button.isEnabled() and not ongoing_tab.move_places_button.isEnabled()

    assert ongoing_tab.add_places() is not None

    names = [track.name for track in read_reaper_project(project_path.read_text(encoding="utf-8")).tracks]
    assert "Places" in names
    assert ongoing_tab.status_label.text().startswith("Places added: Taverne, Forêt.")
    assert list((tmp_path / "saga" / REAPER_BACKUPS_FOLDER_NAME / "e1").iterdir())  # backed up first
    assert ongoing_tab.move_places_button.isEnabled()  # its containers can be moved now


def test_the_users_place_track_is_mapped_then_its_effects_automated(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(PlaceMappingDialog, "exec", lambda _dialog: 1)  # the proposal (Taverne) accepted
    _answer(
        monkeypatch,
        ask_place_tracks_choice=PlaceTracksChoice.BYPASS_PER_EFFECT,
        ask_existing_automation=UserAutomationChoice.AFTER_LAST,
    )
    ongoing_tab, project_path = _open_tab(qtbot, tmp_path, USERS_TAVERNE)

    ongoing_tab.add_places()

    status = ongoing_tab.status_label.text()
    assert "Places added: Forêt." in status and "Effects switched by place: Taverne." in status
    assert "Not automated" not in status
    assert '<PARMENV :bypass 0 1 0.5 "Bypass / ReaEQ"' in project_path.read_text(encoding="utf-8")


def test_cancelling_a_question_writes_nothing(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(PlaceMappingDialog, "exec", lambda _dialog: 1)
    _answer(monkeypatch, ask_place_tracks_choice=None)
    ongoing_tab, project_path = _open_tab(qtbot, tmp_path, USERS_TAVERNE)
    original = project_path.read_text(encoding="utf-8")

    assert ongoing_tab.add_places() is None
    assert project_path.read_text(encoding="utf-8") == original


def test_the_mapping_proposes_tracks_by_their_name_and_the_user_changes_it(qtbot, tmp_path):
    project = read_reaper_project(generate_project_without_places(USERS_TAVERNE, MontageFolder("Music")))

    mapping_dialog = PlaceMappingDialog(None, project, SCRIPT_PLACES, {4: "taverne"})
    qtbot.addWidget(mapping_dialog)

    assert mapping_dialog.tracks_table.model.rowCount() == 3  # Ambiances, Taverne, Music: not the voices
    assert mapping_dialog.get_track_places() == {4: "taverne"}
    mapping_dialog.choose_place(5, "foret")
    mapping_dialog.choose_place(4, "")
    assert mapping_dialog.get_track_places() == {5: "foret"}
