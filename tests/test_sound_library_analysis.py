"""Sound library ▸ Analyze: tags shown, kept in the saved list, only new sounds analysed, written to Reaper.

The models are stand-ins: a sound's tags follow its file name ("horse.wav" → "Horse").
"""

import pytest
from PySide6.QtWidgets import QDialog, QWidget

from easy_saga.core.application.sound_library.library_index import load_library_index
from easy_saga.core.application.sound_library.library_scan import SoundAnalysis
from easy_saga.core.application.sound_library.reaper_database import DATABASE_FILE_NAME
from easy_saga.ui.application.sound_library import reaper_export, sound_analysis_queue, sound_library_window
from easy_saga.ui.common.sound_analysis_settings import get_library_index_path
from easy_saga.ui.application.sound_library.library_folders_setting import add_library_folder
from easy_saga.ui.common.sound_analysis_settings import get_user_glossary, set_fusion_settings
from easy_saga.ui.application.sound_library.sound_library_window import SoundLibraryWindow
from easy_saga.ui.application.sound_library.sound_tags_editor import SoundTagsEditor
from easy_saga.ui.application.sound_library.tag_edit_dialog import TagEditDialog
from easy_saga.core.application.sound_library.sound_tag_fusion import FusionMode


@pytest.fixture
def analysed_paths(monkeypatch):
    """Stand-in models (ready); the paths they analysed, in order."""
    analysed_paths = []

    def analyze_like_its_name(sound, _name_words, _sound_models, _own_words, model_names):
        analysed_paths.append(sound.path)
        label = sound.path.stem.capitalize()
        return SoundAnalysis(model_names, {label: 0.9, "Animal": 0.6}, {label: 0.7, "Animal": 0.66}, (0.1,) * 512, 1.5)

    monkeypatch.setattr(sound_analysis_queue, "analyze_library_sound", analyze_like_its_name)
    monkeypatch.setattr(sound_analysis_queue, "get_shared_sound_models", lambda: None)
    monkeypatch.setattr(sound_library_window, "are_sound_models_downloaded", lambda: True)
    return analysed_paths


def _write_files(root, *relative_paths):
    for relative_path in relative_paths:
        file_path = root / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(b"1234")


def _build_window(qtbot) -> SoundLibraryWindow:
    parent = QWidget()
    qtbot.addWidget(parent)
    window = SoundLibraryWindow(parent)
    window.test_parent = parent  # kept alive with the window (Qt deletes a window with its parent)
    window.show_window()
    qtbot.waitUntil(lambda: not window.is_scanning())
    return window


def _select(window, *names):
    tree = window.folder_tree
    item = next(
        tree.topLevelItem(i) for i in range(tree.topLevelItemCount()) if tree.topLevelItem(i).text(0) == names[0]
    )
    for name in names[1:]:
        item = next(item.child(i) for i in range(item.childCount()) if item.child(i).text(0) == name)
    tree.setCurrentItem(item)
    return item


def _analyze_all(qtbot, window):
    window.analyze_all_button.click()
    qtbot.waitUntil(lambda: not window.analysis_queue.is_running())


def test_analyze_all_tags_every_sound_once(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/horse.wav", "Sons/Water/rain.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select(window, "Sons")
    assert window.sound_list.get_shown_tags("horse.wav") == "Not analysed"
    _analyze_all(qtbot, window)
    assert window.sound_list.get_shown_tags("horse.wav") == "Horse; Animal"
    assert window.sound_list.get_shown_tags("rain.wav") == "Rain; Animal"
    assert window.summary_label.text() == "Folders: 2 · Sounds: 2 · Analysed: 2"
    _analyze_all(qtbot, window)
    assert len(analysed_paths) == 2  # already analysed: not again


def test_analyze_a_folder_from_its_menu(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/horse.wav", "Sons/Water/rain.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    water_item = _select(window, "Sons", "Water")
    window.folder_tree.set_analysis_available(True)
    [analyze_action] = window.folder_tree.build_context_menu(water_item).actions()
    analyze_action.trigger()
    qtbot.waitUntil(lambda: not window.analysis_queue.is_running())
    assert analysed_paths == [tmp_path / "Sons" / "Water" / "rain.wav"]


def test_the_analysis_is_saved_and_kept_while_the_file_is_unchanged(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/horse.wav", "Sons/rain.wav")
    add_library_folder(tmp_path / "Sons")
    _analyze_all(qtbot, _build_window(qtbot))
    [saved_folder] = load_library_index(get_library_index_path())
    assert all(sound.analysis is not None for sound in saved_folder.audio_files)

    (tmp_path / "Sons" / "rain.wav").write_bytes(b"another rain")
    reopened_window = _build_window(qtbot)
    _select(reopened_window, "Sons")
    assert reopened_window.sound_list.get_shown_tags("horse.wav") == "Horse; Animal"
    assert reopened_window.sound_list.get_shown_tags("rain.wav") == "Not analysed"
    _analyze_all(qtbot, reopened_window)
    assert analysed_paths[2:] == [tmp_path / "Sons" / "rain.wav"]


def test_new_tag_settings_show_new_tags_without_analysis(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/horse.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select(window, "Sons")
    _analyze_all(qtbot, window)
    window.analysis_dialog.tag_settings_box.max_tags_spin_box.setValue(1)
    assert window.sound_list.get_shown_tags("horse.wav") == "Horse"
    assert len(analysed_paths) == 1


def test_without_the_models_nothing_can_be_analysed(qtbot, tmp_path):
    _write_files(tmp_path, "Sons/horse.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    assert not window.analyze_all_button.isEnabled()
    [analyze_action] = window.folder_tree.build_context_menu(_select(window, "Sons")).actions()
    assert not analyze_action.isEnabled()


def test_the_tags_are_written_to_reaper(qtbot, tmp_path, analysed_paths, monkeypatch):
    reaper_folder = tmp_path / "REAPER"
    reaper_folder.mkdir()
    (reaper_folder / "reaper.ini").write_text("[reaper_sexplorer]\nNbShortcuts=0\n", encoding="utf-8")
    monkeypatch.setattr(reaper_export, "read_reaper_resource_folder", lambda: reaper_folder)
    monkeypatch.setattr(reaper_export, "is_reaper_running", lambda: False)
    _write_files(tmp_path, "Sons/horse.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _analyze_all(qtbot, window)
    database_text = (reaper_folder / "MediaDB" / DATABASE_FILE_NAME).read_text(encoding="utf-8")
    assert '"u:Horse; Animal"' in database_text
    assert f"Shortcut0={DATABASE_FILE_NAME}" in (reaper_folder / "reaper.ini").read_text(encoding="utf-8")
    assert "Easy Saga sound library" in window.analysis_dialog.reaper_state_label.text()


def test_reaper_open_waits_for_it_to_be_closed(qtbot, tmp_path, analysed_paths, monkeypatch):
    reaper_folder = tmp_path / "REAPER"
    reaper_folder.mkdir()
    (reaper_folder / "reaper.ini").write_text("[reaper_sexplorer]\nNbShortcuts=0\n", encoding="utf-8")
    monkeypatch.setattr(reaper_export, "read_reaper_resource_folder", lambda: reaper_folder)
    monkeypatch.setattr(reaper_export, "is_reaper_running", lambda: True)
    window = _build_window(qtbot)
    window.analysis_dialog.write_reaper_button.click()
    assert "close Reaper" in window.analysis_dialog.reaper_state_label.text()
    assert DATABASE_FILE_NAME not in (reaper_folder / "reaper.ini").read_text(encoding="utf-8")


def test_reaper_ini_is_left_alone_when_it_cannot_be_told_whether_reaper_runs(qtbot, tmp_path, monkeypatch):
    reaper_folder = tmp_path / "REAPER"
    reaper_folder.mkdir()
    (reaper_folder / "reaper.ini").write_text("[reaper_sexplorer]\nNbShortcuts=0\n", encoding="utf-8")
    monkeypatch.setattr(reaper_export, "read_reaper_resource_folder", lambda: reaper_folder)
    monkeypatch.setattr(reaper_export, "is_reaper_running", lambda: None)

    # No library folder: no sound's tags are asked for.
    assert reaper_export.export_to_reaper([], tagging=None) == reaper_export.ReaperExportState.CLOSE_REAPER
    assert DATABASE_FILE_NAME not in (reaper_folder / "reaper.ini").read_text(encoding="utf-8")


def test_weighted_mode_is_a_setting(qtbot, tmp_path, analysed_paths):
    set_fusion_settings(FusionMode.WEIGHTED, 1.0, 8)
    _write_files(tmp_path, "Sons/horse.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select(window, "Sons")
    _analyze_all(qtbot, window)
    assert window.sound_list.get_shown_tags("horse.wav") == "Horse; Animal"


def test_stop_forgets_the_waiting_sounds(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/a.wav", "Sons/b.wav", "Sons/c.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    window.analyze_all_button.click()
    assert window.stop_button.isVisible()
    window.stop_button.click()
    qtbot.waitUntil(lambda: not window.analysis_queue.is_running())
    assert analysed_paths == [tmp_path / "Sons" / "a.wav"]
    assert not window.stop_button.isVisible()


def test_new_own_words_make_the_sounds_analysed_again(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/horse.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _analyze_all(qtbot, window)
    words_field = window.analysis_dialog.tag_settings_box.own_words_field
    words_field.setText("hooves, sword")
    words_field.editingFinished.emit()
    assert window.summary_label.text() == "Folders: 1 · Sounds: 1 · Analysed: 0"
    _analyze_all(qtbot, window)
    assert len(analysed_paths) == 2


def test_analyze_selected_sounds_again_from_their_menu(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/horse.wav", "Sons/rain.wav", "Sons/wind.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select(window, "Sons")
    _analyze_all(qtbot, window)
    for name in ("horse.wav", "wind.wav"):
        window.sound_list._items_by_path[tmp_path / "Sons" / name].setSelected(True)
    analyze_action, _edit_action = window.sound_list.build_context_menu().actions()
    analyze_action.trigger()
    qtbot.waitUntil(lambda: not window.analysis_queue.is_running())
    assert analysed_paths[3:] == [tmp_path / "Sons" / "horse.wav", tmp_path / "Sons" / "wind.wav"]


def _answer_tag_dialog(monkeypatch, deleted_tags, added_text):
    """The tag dialog, answered at once as the user would: delete these tags, add these, OK."""

    def answer(dialog):
        tag_list = dialog.tags_editor.tag_list
        for index in reversed(range(tag_list.count())):
            if tag_list.item(index).text() in deleted_tags:
                tag_list.takeItem(index)
        for tag in added_text.split(", "):
            tag_list.addItem(tag)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(TagEditDialog, "exec", answer)


def test_edit_tags_corrects_a_sound_and_teaches_the_sounds_alike(qtbot, tmp_path, analysed_paths, monkeypatch):
    _write_files(tmp_path, "Sons/horse.wav", "Sons/horse2.wav")  # same stand-in vector: they sound alike
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select(window, "Sons")
    _analyze_all(qtbot, window)
    _answer_tag_dialog(monkeypatch, ["Animal"], "hooves, cobbles")
    window.edit_tags([tmp_path / "Sons" / "horse.wav"])
    assert window.sound_list.get_shown_tags("horse.wav") == "Horse; hooves; cobbles"
    assert window.sound_list.get_shown_tags("horse2.wav") == "Horse2; hooves; cobbles"  # learnt from horse.wav
    window.content.save_now()  # saved within 5 s otherwise
    [saved_folder] = load_library_index(get_library_index_path())
    assert saved_folder.audio_files[0].correction.added == ("hooves", "cobbles")


def test_edit_tags_of_several_sounds_at_once(qtbot, tmp_path, analysed_paths, monkeypatch):
    _write_files(tmp_path, "Sons/a.wav", "Sons/b.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select(window, "Sons")
    _analyze_all(qtbot, window)
    _answer_tag_dialog(monkeypatch, ["Animal"], "door")
    window.edit_tags([tmp_path / "Sons" / "a.wav", tmp_path / "Sons" / "b.wav"])
    assert window.sound_list.get_shown_tags("a.wav") == "A; door"
    assert window.sound_list.get_shown_tags("b.wav") == "B; door"


def test_the_users_glossary_makes_the_sounds_analysed_again(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/bidule_01.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _analyze_all(qtbot, window)
    glossary_box = window.analysis_dialog.tag_settings_box
    glossary_box.glossary_field.setPlainText("bidule = gadget")
    qtbot.waitUntil(lambda: window.summary_label.text().endswith("Analysed: 0"))
    _analyze_all(qtbot, window)
    assert len(analysed_paths) == 2
    [sound] = window.content.list_folders()[0].audio_files
    assert window.content.add_name_words([sound], get_user_glossary())[0][1].words == ("gadget",)


def _select_sounds(window, folder_path, *names):
    window.sound_list.clearSelection()
    for name in names:
        window.sound_list._items_by_path[folder_path / name].setSelected(True)


def _editor_item(window, tag):
    tag_list = window.tags_editor.tag_list
    return next(tag_list.item(i) for i in range(tag_list.count()) if tag_list.item(i).text() == tag)


def test_the_tags_editor_edits_adds_and_deletes(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/horse.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select(window, "Sons")
    _analyze_all(qtbot, window)
    _select_sounds(window, tmp_path / "Sons", "horse.wav")
    assert window.tags_editor.get_tags() == ["Horse", "Animal"]

    _editor_item(window, "Animal").setText("Mammal")  # what a double-click and typing end with
    assert window.sound_list.get_shown_tags("horse.wav") == "Horse; Mammal"

    window.tags_editor.add_tag()
    tag_list = window.tags_editor.tag_list
    tag_list.item(tag_list.count() - 1).setText("hooves")
    assert window.sound_list.get_shown_tags("horse.wav") == "Horse; Mammal; hooves"

    qtbot.wait(10)  # the editor shows the sound's tags again on the next pass
    _editor_item(window, "Horse").setSelected(True)
    window.tags_editor.delete_selected_tags()
    assert window.sound_list.get_shown_tags("horse.wav") == "Mammal; hooves"
    window.content.save_now()
    [saved_folder] = load_library_index(get_library_index_path())
    correction = saved_folder.audio_files[0].correction
    assert (set(correction.added), set(correction.removed)) == ({"Mammal", "hooves"}, {"Horse", "Animal"})


def test_the_tags_editor_changes_every_selected_sound(qtbot, tmp_path, analysed_paths):
    _write_files(tmp_path, "Sons/a.wav", "Sons/b.wav")
    add_library_folder(tmp_path / "Sons")
    window = _build_window(qtbot)
    _select(window, "Sons")
    _analyze_all(qtbot, window)
    _select_sounds(window, tmp_path / "Sons", "a.wav", "b.wav")
    assert window.tags_editor.get_tags() == ["A", "Animal", "B"]
    _editor_item(window, "Animal").setSelected(True)
    window.tags_editor.delete_selected_tags()
    assert (window.sound_list.get_shown_tags("a.wav"), window.sound_list.get_shown_tags("b.wav")) == ("A", "B")


def test_an_empty_new_tag_goes_away(qtbot):
    editor = SoundTagsEditor()
    qtbot.addWidget(editor)
    edits = []
    editor.tags_edited.connect(lambda removed, added: edits.append((removed, added)))
    editor.show_tags(["Door"])
    editor.add_tag()
    editor.tag_list.closePersistentEditor(editor.tag_list.item(1))
    editor.tag_list.itemDelegate().closeEditor.emit(editor.tag_list, editor.tag_list.itemDelegate().EndEditHint.NoHint)
    assert editor.get_tags() == ["Door"] and editor.tag_list.count() == 1
    assert edits == []
