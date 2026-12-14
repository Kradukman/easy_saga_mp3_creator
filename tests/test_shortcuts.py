"""Tests for the editable shortcuts: defaults, saved choices, conflicts, reset, settings page."""

from PySide6.QtCore import QSettings
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMessageBox

from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.application.shortcuts_page import ShortcutsPage
from easy_saga.ui.common.fixed_shortcuts import LINE_DICTATION_SHORTCUT


def _build_registry(qapp) -> tuple[ShortcutRegistry, QAction, QAction]:
    registry = ShortcutRegistry()
    save_action = QAction("&Save project", qapp)
    export_action = QAction("&Export script", qapp)
    registry.register("file.save_project", save_action, QKeySequence("Ctrl+S"))
    registry.register("file.export_fountain", export_action, QKeySequence("Ctrl+E"))
    return registry, save_action, export_action


def test_a_saved_shortcut_is_applied_at_startup_and_reset_gives_the_default(qapp):
    registry, save_action, _export_action = _build_registry(qapp)
    registry.set_shortcut("file.save_project", QKeySequence("Ctrl+Shift+K"))

    restarted_registry, restarted_save_action, _ = _build_registry(qapp)

    assert restarted_save_action.shortcut() == QKeySequence("Ctrl+Shift+K")
    restarted_registry.reset("file.save_project")
    assert restarted_save_action.shortcut() == QKeySequence("Ctrl+S")
    assert _build_registry(qapp)[1].shortcut() == QKeySequence("Ctrl+S")


def test_conflicts_are_found_and_names_have_no_mnemonic(qapp):
    registry, _save_action, _export_action = _build_registry(qapp)

    assert registry.find_conflicts(QKeySequence("Ctrl+E")) == ["file.export_fountain"]
    assert registry.find_conflicts(QKeySequence("Ctrl+E"), ignored_action_id="file.export_fountain") == []
    assert registry.get_action_name("file.save_project") == "Save project"


def test_the_shortcuts_page_changes_an_action_and_takes_a_used_shortcut_when_agreed(qtbot, qapp, monkeypatch):
    registry, save_action, export_action = _build_registry(qapp)
    shortcuts_page = ShortcutsPage(registry)
    qtbot.addWidget(shortcuts_page)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    save_row_edit = shortcuts_page.shortcuts_table.cellWidget(0, 1)

    save_row_edit.setKeySequence(QKeySequence("Ctrl+E"))
    save_row_edit.editingFinished.emit()

    assert save_action.shortcut() == QKeySequence("Ctrl+E")
    assert export_action.shortcut().isEmpty()  # it gave its shortcut away
    shortcuts_page.search_field.setText("export")
    assert shortcuts_page.shortcuts_table.isRowHidden(0) and not shortcuts_page.shortcuts_table.isRowHidden(1)


def test_each_row_resets_its_shortcut_with_an_icon(qtbot, qapp):
    registry, save_action, _export_action = _build_registry(qapp)
    shortcuts_page = ShortcutsPage(registry)
    qtbot.addWidget(shortcuts_page)
    save_row_edit = shortcuts_page.shortcuts_table.cellWidget(0, 1)
    save_row_edit.setKeySequence(QKeySequence("Ctrl+K"))
    save_row_edit.editingFinished.emit()
    default_shortcut = registry.list_shortcuts()[0].default_sequence

    reset_button = shortcuts_page.shortcuts_table.cellWidget(0, 2)  # beside the shortcut it resets
    assert reset_button.text() == "" and not reset_button.icon().isNull()
    assert reset_button.toolTip() == "Reset to the default shortcut"
    reset_button.click()

    assert save_action.shortcut() == default_shortcut


def test_the_reset_column_stays_narrow(qtbot, qapp):
    registry, _save_action, _export_action = _build_registry(qapp)
    shortcuts_page = ShortcutsPage(registry)
    qtbot.addWidget(shortcuts_page)
    shortcuts_page.resize(700, 400)
    shortcuts_page.show()
    header = shortcuts_page.shortcuts_table.horizontalHeader()

    qtbot.waitUntil(lambda: header.sectionSize(2) < 80)  # the columns are fitted a moment after the rows are shown
    assert header.sectionSize(2) < header.sectionSize(3)


def test_a_shortcut_saved_under_an_old_action_id_is_still_applied(qapp):
    QSettings().setValue("shortcuts/view.toggle_chapter_panel", "Ctrl+Shift+J")
    toggle_action = QAction("Scenes", qapp)

    ShortcutRegistry().register("view.toggle_navigator", toggle_action, QKeySequence("C"))

    assert toggle_action.shortcut() == QKeySequence("Ctrl+Shift+J")


def test_the_shortcuts_of_the_removed_application_menu_follow_its_actions(qapp):
    QSettings().setValue("shortcuts/application.sound_library", "Ctrl+Shift+L")
    sound_library_action = QAction("Sound library…", qapp)

    ShortcutRegistry().register("view.sound_library", sound_library_action, QKeySequence())

    assert sound_library_action.shortcut() == QKeySequence("Ctrl+Shift+L")


def test_a_key_of_a_fixed_shortcut_is_refused_with_its_name(qtbot, qapp, monkeypatch):
    registry, save_action, _export_action = _build_registry(qapp)
    shortcuts_page = ShortcutsPage(registry)
    qtbot.addWidget(shortcuts_page)
    told = []
    monkeypatch.setattr(QMessageBox, "information", lambda _parent, _title, text: told.append(text))
    save_row_edit = shortcuts_page.shortcuts_table.cellWidget(0, 1)

    save_row_edit.setKeySequence(QKeySequence(LINE_DICTATION_SHORTCUT))
    save_row_edit.editingFinished.emit()

    assert save_action.shortcut() == QKeySequence("Ctrl+S")
    assert save_row_edit.keySequence() == QKeySequence("Ctrl+S")
    assert len(told) == 1 and "Dictate the line" in told[0]
