"""Edit and Mix ▸ Ongoing: the Reaper projects the app wrote, opened again by a double-click, removed from the list."""

from datetime import datetime
from pathlib import Path

from easy_saga.core.episode.montage.reaper_backups import ProjectBackup
from easy_saga.ui.common.file_reveal import get_reveal_action_text
from easy_saga.ui.episode.montage import generated_projects_list
from easy_saga.ui.episode.montage.generated_projects_list import GeneratedProjectsList


def _build_list(qtbot, project_paths=()) -> GeneratedProjectsList:
    projects_list = GeneratedProjectsList()
    qtbot.addWidget(projects_list)
    projects_list.set_project_paths(tuple(str(path) for path in project_paths))
    return projects_list


def test_the_list_is_hidden_while_no_project_was_written(qtbot, tmp_path):
    projects_list = _build_list(qtbot)
    assert projects_list.isHidden()

    projects_list.set_project_paths((str(tmp_path / "Episode 1.rpp"),))
    assert not projects_list.isHidden()


def test_a_written_project_opens_and_a_missing_one_is_in_italics_and_does_not(qtbot, tmp_path):
    written_path = tmp_path / "Episode 1.rpp"
    written_path.write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    missing_path = tmp_path / "gone.rpp"
    projects_list = _build_list(qtbot, (written_path, missing_path))
    table = projects_list.projects_table
    written_row, missing_row = table.rows
    chosen_paths = []
    projects_list.project_chosen.connect(chosen_paths.append)

    table.row_activated.emit(missing_row)
    table.row_activated.emit(written_row)

    assert chosen_paths == [written_path]
    assert table.list_shown_rows()[1][2] == "File not found"
    assert table.get_source_item(1, 0).font().italic() and not table.get_source_item(0, 0).font().italic()


def _menu_texts(menu):
    return [action.text() for action in menu.actions()]


def test_a_project_is_removed_from_the_list_by_its_menu(qtbot, tmp_path):
    projects_list = _build_list(qtbot, (tmp_path / "gone.rpp",))
    forgotten_paths = []
    projects_list.project_forgotten.connect(forgotten_paths.append)
    row_menu = projects_list.projects_table.build_row_menu(projects_list.projects_table.rows[0])
    open_action = next(action for action in row_menu.actions() if action.text() == "Open")
    remove_action = row_menu.actions()[-1]

    assert not open_action.isEnabled()
    remove_action.trigger()
    assert forgotten_paths == [Path(tmp_path / "gone.rpp")]


def test_a_missing_project_can_be_browsed_for_and_restored_from_its_backups(qtbot, tmp_path):
    missing_path = tmp_path / "gone.rpp"
    older = ProjectBackup(tmp_path / "gone 1.rpp", datetime(2026, 12, 1, 10, 0))
    newer = ProjectBackup(tmp_path / "gone 2.rpp", datetime(2026, 12, 2, 10, 0))
    projects_list = _build_list(qtbot, (missing_path,))
    projects_list.find_backups = lambda _path: [newer, older]
    reconnects, restores = [], []
    projects_list.reconnect_requested.connect(reconnects.append)
    projects_list.restore_requested.connect(lambda path, backup: restores.append((path, backup)))
    row_menu = projects_list.projects_table.build_row_menu(projects_list.projects_table.rows[0])

    assert "Browse…" in _menu_texts(row_menu)
    next(action for action in row_menu.actions() if action.text() == "Browse…").trigger()
    backups_menu = next(action.menu() for action in row_menu.actions() if action.text() == "Use a backup")
    assert len(backups_menu.actions()) == 2
    backups_menu.actions()[0].trigger()

    assert reconnects == [missing_path]
    assert restores == [(missing_path, newer)]


def test_a_project_still_there_has_no_browse_and_says_when_it_has_no_backup(qtbot, tmp_path):
    written_path = tmp_path / "Episode 1.rpp"
    written_path.write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    projects_list = _build_list(qtbot, (written_path,))
    row_menu = projects_list.projects_table.build_row_menu(projects_list.projects_table.rows[0])

    assert "Browse…" not in _menu_texts(row_menu)
    backups_menu = next(action.menu() for action in row_menu.actions() if action.text() == "Use a backup")
    assert _menu_texts(backups_menu) == ["No backup"] and not backups_menu.actions()[0].isEnabled()


def test_show_in_finder_shows_the_project_or_the_folder_of_one_that_is_gone(qtbot, tmp_path, monkeypatch):
    written_path = tmp_path / "Episode 1.rpp"
    written_path.write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    shown = []
    monkeypatch.setattr(generated_projects_list, "reveal_in_file_manager", lambda path: shown.append(path) or True)
    projects_list = _build_list(qtbot, (written_path, tmp_path / "gone.rpp", tmp_path / "no folder" / "gone.rpp"))
    entry_text = get_reveal_action_text()

    reveal_actions = [
        next(
            action
            for action in projects_list.projects_table.build_row_menu(row).actions()
            if action.text() == entry_text
        )
        for row in projects_list.projects_table.rows
    ]
    for reveal_action in reveal_actions:
        reveal_action.trigger()

    assert [reveal_action.isEnabled() for reveal_action in reveal_actions] == [True, True, False]
    assert shown == [written_path, tmp_path]


def test_a_project_is_dragged_as_its_file_and_one_that_is_gone_carries_nothing(qtbot, tmp_path):
    written_path = tmp_path / "Episode 1.rpp"
    written_path.write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    projects_list = _build_list(qtbot, (written_path, tmp_path / "gone.rpp"))
    written_row, missing_row = projects_list.projects_table.rows
    drag = projects_list.projects_table.row_drag

    assert [Path(url.toLocalFile()) for url in drag.build_mime_data([written_row]).urls()] == [written_path]
    assert drag.build_mime_data([missing_row]).urls() == []
