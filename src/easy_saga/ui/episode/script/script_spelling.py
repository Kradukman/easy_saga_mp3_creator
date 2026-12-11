"""Spelling of the dialogs in the Script tab's editor: the underlines and the right-click fixes, like a word processor.

`ScriptSpelling` gives the editor what to underline (red: a word the dictionary does not know; blue: spacing) and
adds the actions at the top of the editor's right-click menu: the suggested words, "Ignore", "Add to the
dictionary" (the project's, for every episode), the spacing fix, "Fix all spacing", and the "Check spelling" switch
(remembered for every episode). Nothing is ever changed without a click. The check itself is
`core/episode/script/dialog_spelling.py`; names of the project's characters are always accepted.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.script.dialog_spelling import (
    SPELLING,
    DialogSpellChecker,
    SpellingIssue,
    detect_dialog_language,
)
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.line_types import is_dialog_type
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor

_CHECK_SPELLING_SETTING = "script/check_spelling"


class ScriptSpelling(QObject):
    """The episode's spell checker (language, accepted words) and its menu actions."""

    dictionary_word_added = Signal(str)  # "Add to the dictionary": the project keeps the word

    def __init__(self, script_editor: ScriptEditor, list_character_names: Callable[[], tuple[str, ...]]) -> None:
        super().__init__(script_editor)
        self._script_editor = script_editor
        self._list_character_names = list_character_names
        self._spell_checker = DialogSpellChecker()
        self._dictionary_words: tuple[str, ...] = ()
        self._ignored_words: set[str] = set()  # "Ignore": for this session
        self._drawn_check_state: tuple | None = None  # (is on, language, accepted words) last given to the editor
        self.check_spelling_action = QAction(self, checkable=True)
        self.check_spelling_action.setChecked(_read_check_spelling_choice())
        self.check_spelling_action.toggled.connect(self._on_check_spelling_toggled)
        self.retranslate()

    def set_dictionary_words(self, dictionary_words: tuple[str, ...]) -> None:
        """The project's own words, never underlined; the spelling is checked again."""
        self._dictionary_words = dictionary_words
        self.refresh()

    def follow_script(self, script_elements: list[ScriptElement]) -> None:
        """A new script: its language (French or English) from its dialogs, and its characters' names."""
        dialog_texts = [element.text for element in script_elements if is_dialog_type(element.element_type)]
        self._spell_checker.language = detect_dialog_language(dialog_texts)
        self.refresh()

    def refresh(self) -> None:
        """Underline again if the accepted words (names, dictionary, ignored words) or the switch changed.

        Called after every edit: an unchanged check is not drawn again (long scripts stay fluid).
        """
        self.check_spelling_action.setChecked(_read_check_spelling_choice())  # maybe changed in another episode
        is_on = self.check_spelling_action.isChecked()
        accepted_words = (*self._list_character_names(), *self._dictionary_words, *sorted(self._ignored_words))
        check_state = (is_on, self._spell_checker.language, accepted_words)
        if check_state == self._drawn_check_state:
            return
        self._drawn_check_state = check_state
        self._spell_checker.set_accepted_words(accepted_words)
        self._script_editor.set_spelling_check(self._spell_checker.find_issues if is_on else None)

    def add_actions(self, context_menu: QMenu, element_index: int, position_in_element: int) -> None:
        """At the top of the editor's menu: the fixes of the issue under the mouse; the switch at the bottom."""
        if self._script_editor.isReadOnly():
            return
        issue = self._find_issue_at(element_index, position_in_element)
        fix_actions = self._build_fix_actions(context_menu, element_index, issue) if issue else []
        if fix_actions:
            first_action = context_menu.actions()[0] if context_menu.actions() else None
            context_menu.insertActions(first_action, fix_actions)
            context_menu.insertSeparator(first_action)
        context_menu.addSeparator()
        context_menu.addAction(self.check_spelling_action)

    def retranslate(self) -> None:
        self.check_spelling_action.setText(self.tr("Check spelling"))

    def _find_issue_at(self, element_index: int, position_in_element: int) -> SpellingIssue | None:
        element = self._script_editor.get_elements()[element_index]
        if not self.check_spelling_action.isChecked() or not is_dialog_type(element.element_type):
            return None
        issues = self._spell_checker.find_issues(element.text)
        return next((issue for issue in issues if issue.start <= position_in_element <= issue.end), None)

    def _build_fix_actions(self, context_menu: QMenu, element_index: int, issue: SpellingIssue) -> list[QAction]:
        element_text = self._script_editor.get_elements()[element_index].text
        flagged_text = element_text[issue.start : issue.end]
        if issue.kind != SPELLING:
            fix_action = QAction(self.tr("Fix the spacing"), context_menu)
            fix_action.triggered.connect(lambda: self._replace(element_index, issue, issue.replacement))
            fix_all_action = QAction(self.tr("Fix all spacing in the dialogs"), context_menu)
            fix_all_action.triggered.connect(self._fix_all_spacing)
            return [fix_action, fix_all_action]
        fix_actions = []
        for suggested_word in self._spell_checker.suggest_corrections(flagged_text):
            suggestion_action = QAction(suggested_word, context_menu)
            suggestion_font = QFont(suggestion_action.font())
            suggestion_font.setBold(True)  # the suggestions stand out, as in word processors
            suggestion_action.setFont(suggestion_font)
            suggestion_action.triggered.connect(
                lambda _checked=False, word=suggested_word: self._replace(element_index, issue, word)
            )
            fix_actions.append(suggestion_action)
        if not fix_actions:
            no_suggestion_action = QAction(self.tr("No suggestion"), context_menu)
            no_suggestion_action.setEnabled(False)
            fix_actions.append(no_suggestion_action)
        ignore_action = QAction(self.tr("Ignore “{0}”").format(flagged_text), context_menu)
        ignore_action.triggered.connect(lambda: self._ignore(flagged_text))
        add_action = QAction(self.tr("Add “{0}” to the dictionary").format(flagged_text), context_menu)
        add_action.triggered.connect(lambda: self.dictionary_word_added.emit(flagged_text))
        return [*fix_actions, ignore_action, add_action]

    def _replace(self, element_index: int, issue: SpellingIssue, new_text: str) -> None:
        self._script_editor.replace_text_ranges([(element_index, issue.start, issue.end, new_text)])

    def _ignore(self, word: str) -> None:
        self._ignored_words.add(word)
        self.refresh()

    def _fix_all_spacing(self) -> None:
        """Every spacing issue of every dialog line, in one undo step (the words' formats stay)."""
        replacements = [
            (element_index, issue.start, issue.end, issue.replacement)
            for element_index, element in enumerate(self._script_editor.get_elements())
            if is_dialog_type(element.element_type)
            for issue in self._spell_checker.find_issues(element.text)
            if issue.kind != SPELLING
        ]
        if replacements:
            self._script_editor.replace_text_ranges(replacements)

    def _on_check_spelling_toggled(self, is_on: bool) -> None:
        QSettings().setValue(_CHECK_SPELLING_SETTING, is_on)
        self.refresh()


def _read_check_spelling_choice() -> bool:
    return QSettings().value(_CHECK_SPELLING_SETTING, True, type=bool)
