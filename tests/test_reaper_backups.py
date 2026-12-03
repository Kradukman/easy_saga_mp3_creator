"""The copies of Reaper projects kept in the Easy Saga project: made, then found again newest first."""

from datetime import datetime

from easy_saga.core.episode.montage.reaper_backups import back_up_reaper_project, list_project_backups
from easy_saga.core.episode.montage.reaper_project_tidying import REAPER_BACKUPS_FOLDER_NAME


def test_a_projects_backups_are_found_newest_first_and_others_are_ignored(tmp_path):
    project_path = tmp_path / "Episode 1.rpp"
    project_path.write_text("first", encoding="utf-8")
    first = back_up_reaper_project(tmp_path / "saga", "e1", project_path, datetime(2026, 12, 1, 9, 0))
    project_path.write_text("second", encoding="utf-8")
    second = back_up_reaper_project(tmp_path / "saga", "e1", project_path, datetime(2026, 12, 2, 9, 0))
    other_project = tmp_path / "Episode 10.rpp"
    other_project.write_text("other", encoding="utf-8")
    back_up_reaper_project(tmp_path / "saga", "e1", other_project, datetime(2026, 12, 3, 9, 0))
    backups_folder = tmp_path / "saga" / REAPER_BACKUPS_FOLDER_NAME / "e1"
    (backups_folder / "Episode 1 notes.rpp").write_text("", encoding="utf-8")  # not a date: not a backup

    backups = list_project_backups(tmp_path / "saga", "e1", project_path)

    assert [backup.path for backup in backups] == [second, first]
    assert backups[0].moment == datetime(2026, 12, 2, 9, 0)
    assert first.read_text(encoding="utf-8") == "first"


def test_no_backups_folder_means_no_backup(tmp_path):
    assert list_project_backups(tmp_path / "saga", "e1", tmp_path / "Episode 1.rpp") == []
