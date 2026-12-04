"""The Montage feature's tabs: Characters (plugins) first, then Before (the rough montage), then Ongoing (tidying a
Reaper project)."""

from pathlib import Path

from easy_saga.ui.episode.montage.montage_section import (
    BEFORE_VIEW,
    CHARACTERS_VIEW,
    ONGOING_TAB_INDEX,
    ONGOING_VIEW,
    MontageSection,
)
from easy_saga.ui.episode.montage.montage_tab import MontageInputs


def _build_section(qtbot) -> MontageSection:
    montage_section = MontageSection(lambda: MontageInputs("Episode 1", (), (), {}))
    qtbot.addWidget(montage_section)
    return montage_section


def test_characters_is_the_first_tab_and_shown_first_then_before_then_ongoing(qtbot):
    montage_section = _build_section(qtbot)
    buttons = montage_section.view_selector.view_buttons

    assert [button.text() for button in buttons.values()] == ["Characters", "Places", "Before", "Ongoing", "Mapping"]
    assert buttons[CHARACTERS_VIEW].isChecked()
    assert montage_section.tab_pages.currentWidget() is montage_section.characters_tab

    buttons[BEFORE_VIEW].click()
    assert montage_section.tab_pages.currentWidget() is montage_section.before_tab
    assert montage_section.before_tab.generate_button.text() == "Generate Reaper project…"


def test_ongoing_is_the_second_tab_and_tidies_a_reaper_project(qtbot):
    montage_section = _build_section(qtbot)

    montage_section.view_selector.view_buttons[ONGOING_VIEW].click()

    assert montage_section.tab_pages.currentWidget() is montage_section.ongoing_tab
    assert montage_section.ongoing_tab.title_label.text() == "Edit and Mix ▸ Ongoing"
    assert montage_section.ongoing_tab.tidy_button.text() == "Tidy the Reaper project"
    montage_section.show_tab(ONGOING_TAB_INDEX)
    assert montage_section.view_selector.view_buttons[ONGOING_VIEW].isChecked()


def test_a_generated_project_is_listed_in_ongoing_remembered_and_opened_from_there(qtbot, tmp_path):
    montage_section = MontageSection(lambda: MontageInputs("Episode 1", (), (), {}), ("/old/montage.rpp",))
    qtbot.addWidget(montage_section)
    project_path = tmp_path / "Episode 1.rpp"
    project_path.write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")

    with qtbot.waitSignal(montage_section.generated_projects_changed):
        montage_section.before_tab.project_generated.emit(project_path)

    assert montage_section.montage_project_paths == (str(project_path), "/old/montage.rpp")
    projects_list = montage_section.ongoing_tab.generated_projects
    assert [row.path for row in projects_list.projects_table.rows] == [project_path, Path("/old/montage.rpp")]
    projects_list.projects_table.row_activated.emit(projects_list.projects_table.rows[0])
    assert montage_section.ongoing_tab.file_label.text() == str(project_path)

    projects_list.project_forgotten.emit(Path("/old/montage.rpp"))
    assert montage_section.montage_project_paths == (str(project_path),)


def test_open_in_reaper_offers_the_latest_project_remembered_when_its_file_is_there(qtbot, tmp_path):
    latest_path = tmp_path / "Episode 1.rpp"
    latest_path.write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    remembered = MontageSection(lambda: MontageInputs("Episode 1", (), (), {}), (str(latest_path), "/old.rpp"))
    gone = MontageSection(lambda: MontageInputs("Episode 1", (), (), {}), ("/gone/Episode 1.rpp",))
    qtbot.addWidget(remembered)
    qtbot.addWidget(gone)

    assert not remembered.before_tab.open_in_reaper_button.isHidden()
    assert remembered.before_tab.open_in_reaper_button.toolTip() == str(latest_path)
    assert gone.before_tab.open_in_reaper_button.isHidden()


def test_a_project_found_again_keeps_its_place_in_the_list_and_is_saved(qtbot, tmp_path):
    montage_section = MontageSection(lambda: MontageInputs("Episode 1", (), (), {}), ("/a.rpp", "/gone.rpp", "/c.rpp"))
    qtbot.addWidget(montage_section)
    moved_path = tmp_path / "moved.rpp"

    with qtbot.waitSignal(montage_section.generated_projects_changed):
        montage_section.ongoing_tab.picker.project_relocated.emit(Path("/gone.rpp"), moved_path)

    assert montage_section.montage_project_paths == ("/a.rpp", str(moved_path), "/c.rpp")
    mapping_list = montage_section.mapping_tab.picker.generated_projects  # Mapping lists the same projects
    assert [str(row.path) for row in mapping_list.projects_table.rows][1] == str(moved_path)


def test_the_project_folder_goes_to_both_tabs(qtbot, tmp_path):
    montage_section = _build_section(qtbot)
    montage_section.set_project_folder(tmp_path)
    assert montage_section.before_tab._project_folder == montage_section.ongoing_tab._project_folder == tmp_path
