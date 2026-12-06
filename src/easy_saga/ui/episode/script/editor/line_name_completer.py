"""While a Character line is typed, the known character names starting like it are proposed in a list."""

from PySide6.QtCore import QObject, QStringListModel, Qt, Signal
from PySide6.QtWidgets import QCompleter, QTextEdit

from easy_saga.core.episode.script.name_matching import name_key

_POPUP_EXTRA_WIDTH = 24


class CharacterNameCompleter(QObject):
    """The completion list of a text editor; `name_chosen` with the name picked in it."""

    name_chosen = Signal(str)

    def __init__(self, text_edit: QTextEdit) -> None:
        super().__init__(text_edit)
        self._text_edit = text_edit
        self._names_model = QStringListModel(self)
        self.completer = QCompleter(self._names_model, self)
        self.completer.setWidget(text_edit)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.activated[str].connect(self.name_chosen)

    def set_names(self, character_names: tuple[str, ...]) -> None:
        self._names_model.setStringList(list(character_names))

    def is_shown(self) -> bool:
        return self.completer.popup().isVisible()

    def hide(self) -> None:
        self.completer.popup().hide()

    def propose_for(self, typed_name: str) -> None:
        """The names starting like what is typed (nothing for a name already known)."""
        known_keys = {name_key(name) for name in self._names_model.stringList()}
        if not typed_name or name_key(typed_name) in known_keys:
            self.hide()
            return
        self.completer.setCompletionPrefix(typed_name)
        if self.completer.completionCount() == 0:
            self.hide()
            return
        popup_rect = self._text_edit.cursorRect()
        popup_rect.setWidth(self.completer.popup().sizeHintForColumn(0) + _POPUP_EXTRA_WIDTH)
        self.completer.complete(popup_rect)
