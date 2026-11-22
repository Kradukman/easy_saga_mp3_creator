"""Tests for the spelling of the dialogs in the Script tab: underlines, right-click fixes, the project dictionary."""

from pathlib import Path

from PySide6.QtGui import QTextCharFormat
from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.i18n import LanguageManager
from easy_saga.ui.episode.script.script_tab import ScriptTab
from easy_saga.ui.main_window import MainWindow


def _build_tab(qtbot, dialog_text: str, *other_dialog_texts: str) -> ScriptTab:
    """A Script tab whose editor holds NELI, then this dialog line (then KERGAN's other dialog lines)."""
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    elements = [
        ScriptElement(ScriptElementType.CHARACTER, "NELI"),
        ScriptElement(ScriptElementType.DIALOG, dialog_text),
    ]
    for other_dialog_text in other_dialog_texts:
        elements += [
            ScriptElement(ScriptElementType.CHARACTER, "KERGAN"),
            ScriptElement(ScriptElementType.DIALOG, other_dialog_text),
        ]
    script_tab.script_editor.set_elements(elements)
    script_tab._on_editor_elements_changed()
    script_tab.spelling.follow_script(script_tab.script_editor.get_elements())
    return script_tab


def _spelling_menu(script_tab: ScriptTab, position_in_dialog: int) -> QMenu:
    context_menu = QMenu()
    context_menu.addAction("Copy")  # the editor's standard actions come first
    script_tab.spelling.add_actions(context_menu, 1, position_in_dialog)
    return context_menu


def _action_texts(context_menu: QMenu) -> list[str]:
    return [action.text() for action in context_menu.actions() if action.text()]


def _is_underlined(script_tab: ScriptTab, position_in_dialog: int) -> bool:
    dialog_block = script_tab.script_editor.list_element_blocks()[1]
    for format_range in dialog_block.layout().formats():
        if format_range.start <= position_in_dialog < format_range.start + format_range.length:
            return format_range.format.underlineStyle() == QTextCharFormat.UnderlineStyle.SpellCheckUnderline
    return False


def test_a_typo_is_underlined_and_a_suggestion_fixes_it(qtbot):
    script_tab = _build_tab(qtbot, "La navete part.")
    assert _is_underlined(script_tab, 4) and not _is_underlined(script_tab, 0)

    spelling_menu = _spelling_menu(script_tab, 4)

    assert _action_texts(spelling_menu)[0] == "navette"  # suggestions at the top, before Copy
    assert "Copy" in _action_texts(spelling_menu) and "Check spelling" in _action_texts(spelling_menu)
    spelling_menu.actions()[0].trigger()
    assert script_tab.script_editor.get_elements()[1].text == "La navette part."


def test_ignore_and_add_to_the_dictionary_accept_the_word(qtbot):
    script_tab = _build_tab(qtbot, "On glandouille, zarbi.")
    glandouille_menu = _spelling_menu(script_tab, 4)  # kept: its actions live with it

    _find_action(glandouille_menu, "Ignore").trigger()
    assert not _is_underlined(script_tab, 4)

    zarbi_menu = _spelling_menu(script_tab, 17)
    with qtbot.waitSignal(script_tab.spelling.dictionary_word_added) as added_signal:
        _find_action(zarbi_menu, "Add “zarbi”").trigger()
    assert added_signal.args == ["zarbi"]


def _find_action(context_menu: QMenu, text_start: str):
    return next(action for action in context_menu.actions() if action.text().startswith(text_start))


def test_fix_all_spacing_fixes_every_dialog_in_one_step(qtbot):
    script_tab = _build_tab(qtbot, "Vite!  Partez.", "Quoi?  Déjà.")
    spelling_menu = _spelling_menu(script_tab, 4)
    assert _action_texts(spelling_menu)[:2] == ["Fix the spacing", "Fix all spacing in the dialogs"]

    spelling_menu.actions()[1].trigger()

    dialog_texts = [element.text for element in script_tab.script_editor.get_elements()[1::2]]
    assert dialog_texts == ["Vite ! Partez.", "Quoi ? Déjà."]  # the other dialog too
    script_tab.script_editor.undo()  # one step
    dialog_texts = [element.text for element in script_tab.script_editor.get_elements()[1::2]]
    assert dialog_texts == ["Vite!  Partez.", "Quoi?  Déjà."]


def test_the_switch_turns_the_underlines_off_for_every_episode(qtbot):
    script_tab = _build_tab(qtbot, "La navete part.")

    script_tab.spelling.check_spelling_action.trigger()

    assert not _is_underlined(script_tab, 4)
    other_tab = _build_tab(qtbot, "Une autre navete.")
    assert not other_tab.spelling.check_spelling_action.isChecked()


def test_a_word_added_to_the_dictionary_is_saved_and_accepted_in_every_episode(qtbot, tmp_path: Path):
    window = MainWindow(LanguageManager())
    qtbot.addWidget(window)
    script_tab = window.episode_pages.get_current_script_tab()

    script_tab.spelling.dictionary_word_added.emit("glandouille")

    assert window.project_controller.get_project().dictionary_words == ("glandouille",)
    window.episode_pages.add_new_episode()
    new_tab = window.episode_pages.get_current_script_tab()
    assert new_tab.spelling._spell_checker.is_accepted_word("glandouille")
