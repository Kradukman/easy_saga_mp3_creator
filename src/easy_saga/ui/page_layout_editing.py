"""Creating and editing the user's page layouts, from the layout list of an episode."""

from PySide6.QtCore import QCoreApplication, QObject
from PySide6.QtWidgets import QMainWindow

from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT, ScriptPageLayout, build_custom_layout
from easy_saga.ui.episode.episode_pages import EpisodePages
from easy_saga.ui.episode.script.editor.page_layout_dialog import PageLayoutDialog
from easy_saga.ui.project_controller import ProjectController


class PageLayoutEditing(QObject):
    """Creating and editing the user's page layouts, from the layout list of an episode."""

    def __init__(self, window: QMainWindow, project_controller: ProjectController, episode_pages: EpisodePages) -> None:
        super().__init__(window)
        self._window = window
        self._project_controller = project_controller
        self._episode_pages = episode_pages

    def edit_layout(self, page_layout: ScriptPageLayout, is_new: bool) -> None:
        """Create a layout (from the current one) or edit one of the user's layouts, then use it."""
        page_layouts = self._project_controller.get_page_layouts()
        if is_new:
            base_layout = US_PODCAST_LAYOUT if page_layout.uses_source_formatting else page_layout
            page_layout = build_custom_layout(
                base_layout,
                page_layouts,
                QCoreApplication.translate("MainWindow", "My layout {0}").format(len(page_layouts) + 1),
            )
        layout_dialog = PageLayoutDialog(page_layout, can_delete=not is_new, parent=self._window)
        if not layout_dialog.exec():
            return
        other_layouts = tuple(existing for existing in page_layouts if existing.key != page_layout.key)
        if layout_dialog.is_deletion_requested:
            self._project_controller.set_page_layouts(other_layouts)
            return
        edited_layout = layout_dialog.get_page_layout()
        kept_order_layouts = tuple(
            edited_layout if existing.key == page_layout.key else existing for existing in page_layouts
        )
        self._project_controller.set_page_layouts(kept_order_layouts if not is_new else (*other_layouts, edited_layout))
        self._episode_pages.get_current_script_tab().show_page_layout(edited_layout.key)
