"""Rename a character of the project everywhere: ask the new name, ask before merging, then rename; and undo it.

`CharacterRenameFlow` holds the questions; `ProjectController.rename_character` renames in every episode and in
the project. The Rename character shortcut renames the character the keyboard focus is on.
After any rename or merge (from a menu, a drag, the Characters page…), the status bar offers "Undo", like Tools ▸
Undo the rename (`ProjectController.undo_rename`: refused when something changed since).
"""

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QAbstractItemView, QApplication, QInputDialog, QLabel, QMainWindow, QMessageBox

from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.ui.episode.episode_pages import EpisodePages
from easy_saga.ui.navigation.navigation_sidebar import NavigationSidebar
from easy_saga.ui.project.characters.project_characters_tab import ProjectCharactersTab
from easy_saga.ui.project_controller import ProjectController
from easy_saga.ui.project_file_actions import STATUS_MESSAGE_MILLISECONDS

_UNDO_LINK_MILLISECONDS = 20000  # the status bar's "Undo" stays this long (Tools ▸ Undo the rename stays)


class CharacterRenameFlow(QObject):
    """Rename from a menu, a shortcut, a name typed in place, or the Characters page."""

    def __init__(
        self,
        window: QMainWindow,
        project_controller: ProjectController,
        focus_sources: tuple[NavigationSidebar, ProjectCharactersTab, EpisodePages],
    ) -> None:
        super().__init__(window)
        self._window = window
        self._project_controller = project_controller
        self._sidebar, self._characters_tab, self._episode_pages = focus_sources
        self._undo_link_label = QLabel()  # "NELI → NELIA everywhere · Undo", in the status bar for a while
        self._undo_link_label.linkActivated.connect(lambda _link: self.undo_last_rename())
        self._undo_link_label.hide()
        window.statusBar().addWidget(self._undo_link_label)
        self._undo_link_timer = QTimer(self, singleShot=True, interval=_UNDO_LINK_MILLISECONDS)
        self._undo_link_timer.timeout.connect(self._undo_link_label.hide)
        project_controller.character_renamed.connect(self._show_undo_link)

    def undo_last_rename(self) -> None:
        """Status bar ▸ Undo, Tools ▸ Undo the rename: every episode as before the last rename or merge."""
        self._undo_link_label.hide()
        if self._project_controller.undo_rename():
            self._window.statusBar().showMessage(self.tr("Rename undone."), STATUS_MESSAGE_MILLISECONDS)
        else:
            self._window.statusBar().showMessage(
                self.tr(
                    "The rename cannot be undone any more: a script changed since (the script's own undo still works)."
                ),
                STATUS_MESSAGE_MILLISECONDS,
            )

    def update_undo_action(self, undo_action: QAction) -> None:
        """Tools menu opening: "Undo the rename of NELI" when it can be undone, greyed otherwise."""
        undoable_rename = self._project_controller.get_undoable_rename()
        undo_action.setEnabled(undoable_rename is not None)
        undo_action.setText(
            self.tr("Undo the rename of {0}").format(undoable_rename[0])
            if undoable_rename
            else self.tr("Undo the rename")
        )

    def rename_character(self, old_name: str, new_name: str | None = None) -> None:
        """Ask the new name (unless given), ask before merging with another character, then rename everywhere."""
        if new_name is None:
            new_name, is_accepted = QInputDialog.getText(
                self._window,
                self.tr("Rename character"),
                self.tr("New name of {0}, in every episode:").format(old_name),
                text=old_name,
            )
            if not is_accepted:
                return
        new_name = new_name.strip()
        if not new_name:  # the same name is fine: the cues of the names merged into it are rewritten
            return
        other_name = self._project_controller.find_other_character_name(old_name, new_name)
        if other_name and not self._confirm_character_merge(old_name, other_name):
            return
        self._project_controller.rename_character(old_name, other_name or new_name)

    def rename_focused_character(self) -> None:
        """The Rename character shortcut: the character the focus is on. Where names are edited in place (the
        Characters tables; in the project tree, an episode), the name cell opens for typing instead of a dialog."""
        focused_view = QApplication.focusWidget()
        if focused_view in self._list_views_editing_names_in_place():
            name_index = focused_view.currentIndex().siblingAtColumn(0)
            if name_index.flags() & Qt.ItemFlag.ItemIsEditable:
                focused_view.setCurrentIndex(name_index)
                focused_view.edit(name_index)
                return
        character_name = self._find_focused_character_name()
        if character_name:
            self.rename_character(character_name)
        else:
            self._window.statusBar().showMessage(
                self.tr("Select a character to rename it."), STATUS_MESSAGE_MILLISECONDS
            )

    def on_project_character_changed(self, character_id: str, name: str, description: str) -> None:
        """The Characters page edited a name or a description: a new name renames the character everywhere."""
        old_name = self._get_project_character_name(character_id)
        if old_name and name.strip() and name_key(name) != name_key(old_name):
            self.rename_character(old_name, name)
        current_name = self._get_project_character_name(character_id)
        if current_name:  # gone when merged into another character
            self._project_controller.change_character(character_id, current_name, description)

    def _confirm_character_merge(self, old_name: str, other_name: str) -> bool:
        answer = QMessageBox.question(
            self._window,
            self.tr("Merge characters?"),
            self.tr(
                "{1} already exists. Renaming {0} to {1} merges the two characters: every line of {0} goes to {1}."
            ).format(old_name, other_name),
        )
        return answer == QMessageBox.StandardButton.Yes

    def _list_views_editing_names_in_place(self) -> tuple[QAbstractItemView, ...]:
        views = [self._sidebar, self._characters_tab.characters_tree]
        script_tab = self._episode_pages.get_current_script_tab()
        if script_tab is not None:
            views.append(script_tab.character_overview.characters_tree)
        return tuple(views)

    def _show_undo_link(self, old_name: str, new_name: str) -> None:
        self._undo_link_label.setText(
            self.tr('{0} → {1} in every episode · <a href="undo">Undo</a>').format(old_name, new_name)
        )
        self._undo_link_label.show()
        self._undo_link_timer.start()

    def _find_focused_character_name(self) -> str:
        if QApplication.focusWidget() is self._characters_tab.characters_tree:
            return self._get_project_character_name(self._characters_tab.get_selected_character_id())
        script_tab = self._episode_pages.get_current_script_tab()
        return script_tab.get_focused_character_name() if script_tab is not None else ""

    def _get_project_character_name(self, character_id: str) -> str:
        names_by_id = {
            character.character_id: character.name for character in self._project_controller.get_characters()
        }
        return names_by_id.get(character_id, "")
