"""While a Character or a Place line is typed, the known names starting like it are proposed in a list.

A Character line proposes the characters' names, a "Place and ambience" line the places' names (its framing,
"[Ambiance", left out of the typed text). The keys of the names are read when the names are set, never per keystroke.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, QStringListModel, Qt, Signal
from PySide6.QtWidgets import QCompleter, QTextEdit

from easy_saga.core.episode.montage.script_places import build_place_key, read_place_name
from easy_saga.core.episode.script.line_types import is_cue_type, is_place_type
from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.script_element_type import ScriptElementType

_POPUP_EXTRA_WIDTH = 24


class _ProposedNames:
    """The names proposed for one kind of line, their keys, and how the typed text is read."""

    def __init__(self, build_key: Callable[[str], str], read_typed_name: Callable[[str], str]) -> None:
        self.build_key = build_key
        self.read_typed_name = read_typed_name
        self.names: tuple[str, ...] = ()
        self.keys: frozenset[str] = frozenset()

    def set_names(self, names: tuple[str, ...]) -> None:
        """The names proposed, with their comparison keys."""
        self.names = names
        self.keys = frozenset(self.build_key(name) for name in names)


class LineNameCompleter(QObject):
    """The completion list of a text editor; `name_chosen` with the name picked in it."""

    name_chosen = Signal(str)

    def __init__(self, text_edit: QTextEdit) -> None:
        super().__init__(text_edit)
        self._text_edit = text_edit
        self._character_names = _ProposedNames(name_key, str.strip)
        self._place_names = _ProposedNames(build_place_key, read_place_name)
        self._shown_names: _ProposedNames | None = None  # the names in the model
        self._names_model = QStringListModel(self)
        self.completer = QCompleter(self._names_model, self)
        self.completer.setWidget(text_edit)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.activated[str].connect(self.name_chosen)

    def set_names(self, character_names: tuple[str, ...], place_names: tuple[str, ...]) -> None:
        """The character and place names proposed while typing."""
        self._character_names.set_names(character_names)
        self._place_names.set_names(place_names)
        self._shown_names = None  # the model is filled again at the next proposal

    def is_shown(self) -> bool:
        """True while the proposals are shown."""
        return self.completer.popup().isVisible()

    def hide(self) -> None:
        """Hide the proposals."""
        self.completer.popup().hide()

    def propose_for(self, element_type: ScriptElementType, line_text: str) -> None:
        """The names starting like what is typed in a line of this type (nothing for a name already known)."""
        proposed_names = self._find_proposed_names(element_type)
        typed_name = proposed_names.read_typed_name(line_text) if proposed_names is not None else ""
        if proposed_names is None or not typed_name or proposed_names.build_key(typed_name) in proposed_names.keys:
            self.hide()
            return
        if proposed_names is not self._shown_names:
            self._names_model.setStringList(list(proposed_names.names))
            self._shown_names = proposed_names
        self.completer.setCompletionPrefix(typed_name)
        if self.completer.completionCount() == 0:
            self.hide()
            return
        popup_rect = self._text_edit.cursorRect()
        popup_rect.setWidth(self.completer.popup().sizeHintForColumn(0) + _POPUP_EXTRA_WIDTH)
        self.completer.complete(popup_rect)

    def _find_proposed_names(self, element_type: ScriptElementType) -> _ProposedNames | None:
        if is_cue_type(element_type):
            return self._character_names
        return self._place_names if is_place_type(element_type) else None
