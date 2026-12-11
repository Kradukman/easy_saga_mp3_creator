"""Keyboard shortcuts of the app's actions, editable by the user (Settings ▸ Shortcuts).

Each action is registered once with its default shortcut; the user's own shortcut, if any, is
saved in QSettings ("shortcuts/<action id>") and applied at startup. Typing keys of the script
editor (Return, Tab between line types) are part of writing, not shortcuts: they are not listed.
"""

from dataclasses import dataclass

from PySide6.QtCore import QSettings
from PySide6.QtGui import QAction, QKeySequence

_SETTING_PREFIX = "shortcuts/"
# Action ids renamed since a shortcut may have been saved: current id -> old id, read when nothing is saved.
_OLD_ACTION_IDS = {
    "view.toggle_navigator": "view.toggle_chapter_panel",
    "view.sound_library": "application.sound_library",  # the Application menu, removed
    "file.settings": "application.settings",
}


@dataclass(frozen=True)
class RegisteredShortcut:
    """An action with its default shortcut (the action's text is its translated name)."""

    action_id: str
    action: QAction
    default_sequence: QKeySequence


class ShortcutRegistry:
    """The editable actions, their default and current shortcuts."""

    def __init__(self) -> None:
        self._shortcuts: dict[str, RegisteredShortcut] = {}

    def register(
        self, action_id: str, action: QAction, default_sequence: QKeySequence | QKeySequence.StandardKey
    ) -> None:
        """Make an action's shortcut editable; the user's saved shortcut (or the default) is applied now."""
        if isinstance(default_sequence, QKeySequence.StandardKey):
            default_sequence = QKeySequence(default_sequence)
        self._shortcuts[action_id] = RegisteredShortcut(action_id, action, default_sequence)
        saved_sequence = QSettings().value(_SETTING_PREFIX + action_id)
        if saved_sequence is None and action_id in _OLD_ACTION_IDS:
            saved_sequence = QSettings().value(_SETTING_PREFIX + _OLD_ACTION_IDS[action_id])
        action.setShortcut(QKeySequence(saved_sequence) if saved_sequence is not None else default_sequence)

    def list_shortcuts(self) -> list[RegisteredShortcut]:
        """The registered actions, in registration order (menu order)."""
        return list(self._shortcuts.values())

    def get_sequence(self, action_id: str) -> QKeySequence:
        """The keys of an action."""
        return self._shortcuts[action_id].action.shortcut()

    def set_shortcut(self, action_id: str, sequence: QKeySequence) -> None:
        """Give the action this shortcut (an empty sequence means no shortcut), and remember it."""
        self._shortcuts[action_id].action.setShortcut(sequence)
        QSettings().setValue(_SETTING_PREFIX + action_id, sequence.toString(QKeySequence.SequenceFormat.PortableText))

    def reset(self, action_id: str) -> None:
        """Back to the default shortcut."""
        registered_shortcut = self._shortcuts[action_id]
        registered_shortcut.action.setShortcut(registered_shortcut.default_sequence)
        QSettings().remove(_SETTING_PREFIX + action_id)

    def reset_all(self) -> None:
        """Every action back to its default keys."""
        for action_id in self._shortcuts:
            self.reset(action_id)

    def find_conflicts(self, sequence: QKeySequence, ignored_action_id: str = "") -> list[str]:
        """Ids of the other actions that already use this shortcut."""
        if sequence.isEmpty():
            return []
        return [
            action_id
            for action_id, registered_shortcut in self._shortcuts.items()
            if action_id != ignored_action_id and registered_shortcut.action.shortcut() == sequence
        ]

    def get_action_name(self, action_id: str) -> str:
        """The action's menu text without the & of its mnemonic ("&Save project" -> "Save project")."""
        return self._shortcuts[action_id].action.text().replace("&", "")
