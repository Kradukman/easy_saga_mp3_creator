"""The widgets of the Script tab and how they are laid out (like Qt Designer's `setupUi`).

`build_script_tab_widgets(script_tab)` creates the widgets as attributes of the tab and lays them out; it
connects nothing. The tab and its collaborators wire them.

    view buttons (view_selector)
    tools row: ☰ (navigator_button) + editor toolbar
    navigator | formatting toolbar ........ find bar
              | view_pages: editor, original text, Characters view, list page (search + table)
    info row: file name, AI status, format summary, edit hint
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget

from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.episode.script.character_review.character_overview import CharacterOverview
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.editor.script_editor_toolbar import ScriptEditorToolbar
from easy_saga.ui.episode.script.editor.text_format_toolbar import TextFormatToolbar
from easy_saga.ui.episode.script.script_find_bar import ScriptFindBar
from easy_saga.ui.episode.script.script_highlighter import ScriptHighlighter
from easy_saga.ui.episode.script.script_navigator import ScriptNavigator
from easy_saga.ui.episode.script.script_occurrence_table import ScriptOccurrenceTable
from easy_saga.ui.episode.script.script_text_view import ScriptTextView
from easy_saga.ui.episode.script.script_view_selector import ScriptViewSelector

if TYPE_CHECKING:
    from easy_saga.ui.episode.script.script_tab import ScriptTab


def build_script_tab_widgets(script_tab: "ScriptTab") -> None:
    """Create the tab's widgets (its attributes) and lay them out."""
    _build_texts(script_tab)
    _build_tools(script_tab)
    _build_lists(script_tab)
    script_tab.view_pages = QStackedWidget()  # the full script, the characters view, or the list page
    for view_page in (
        script_tab.script_text_view,
        script_tab.character_overview,
        script_tab.occurrence_page,
        script_tab.script_editor,
    ):
        script_tab.view_pages.addWidget(view_page)
    script_tab.navigator = ScriptNavigator()
    script_tab.scene_panel = script_tab.navigator.scene_panel
    script_tab.character_panel = script_tab.navigator.character_panel
    script_tab.navigator_splitter = QSplitter(Qt.Orientation.Horizontal)
    script_tab.navigator_splitter.addWidget(script_tab.navigator)
    script_tab.navigator_splitter.addWidget(_build_script_area(script_tab))
    script_tab.navigator_splitter.setCollapsible(0, False)  # hidden with the ☰ button, not by dragging
    script_tab.navigator_splitter.setStretchFactor(1, 1)
    script_tab.script_page = QWidget()
    script_page_layout = QVBoxLayout(script_tab.script_page)
    script_page_layout.setContentsMargins(0, 0, 0, 0)
    script_page_layout.addWidget(script_tab.view_selector)
    # Above the splitter, so the navigator starts at the same height as the script text.
    script_page_layout.addWidget(script_tab.script_tools_row)
    script_page_layout.addWidget(script_tab.navigator_splitter, stretch=1)
    main_layout = QVBoxLayout(script_tab)
    main_layout.addWidget(script_tab.script_page, stretch=1)
    main_layout.addLayout(_build_info_row(script_tab))


def _build_texts(script_tab: "ScriptTab") -> None:
    """The editor (default) and the original text colored by type."""
    script_tab.script_editor = ScriptEditor()
    script_tab.script_text_view = ScriptTextView()
    script_tab.script_highlighter = ScriptHighlighter(script_tab.script_text_view.document())
    script_tab.show_original_action = QAction(script_tab, checkable=True)
    script_tab.script_editor.set_read_only_menu_actions([script_tab.show_original_action])


def _build_tools(script_tab: "ScriptTab") -> None:
    """The view buttons, the ☰ button, the editor and formatting toolbars, the find bar and Cmd+F."""
    script_tab.view_selector = ScriptViewSelector()
    script_tab.navigator_button = QToolButton(checkable=True, checked=True, autoRaise=True)
    script_tab.navigator_button.setText("☰")
    script_tab.editor_toolbar = ScriptEditorToolbar()
    script_tab.script_editor.set_script_font(script_tab.editor_toolbar.get_script_font())
    script_tab.text_format_toolbar = TextFormatToolbar()
    script_tab.find_bar = ScriptFindBar()
    script_tab.find_action = QAction(script_tab)
    script_tab.find_action.setShortcut(QKeySequence.StandardKey.Find)
    script_tab.find_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    script_tab.addAction(script_tab.find_action)
    script_tab.script_tools_row = QWidget()
    tools_layout = QHBoxLayout(script_tab.script_tools_row)
    tools_layout.setContentsMargins(0, 0, 0, 0)
    tools_layout.addWidget(script_tab.navigator_button)
    tools_layout.addWidget(script_tab.editor_toolbar, stretch=1)
    tools_layout.addStretch()  # keeps the ☰ on the left when the editor toolbar is hidden


def _build_lists(script_tab: "ScriptTab") -> None:
    """The Characters view, and the list tabs (Scenes, Dialog…): a search field above one shared table."""
    script_tab.character_overview = CharacterOverview()
    script_tab.occurrence_table = ScriptOccurrenceTable()
    script_tab.list_search_field = SearchField()
    script_tab.occurrence_page = QWidget()
    occurrence_layout = QVBoxLayout(script_tab.occurrence_page)
    occurrence_layout.setContentsMargins(0, 0, 0, 0)
    occurrence_layout.addWidget(script_tab.list_search_field)
    occurrence_layout.addWidget(script_tab.occurrence_table, stretch=1)


def _build_script_area(script_tab: "ScriptTab") -> QWidget:
    """Right of the navigator: the formatting toolbar and the find bar (top right) above the chosen view."""
    script_tab.find_bar_row = QWidget()
    find_bar_layout = QHBoxLayout(script_tab.find_bar_row)
    find_bar_layout.setContentsMargins(0, 0, 0, 0)
    find_bar_layout.addWidget(script_tab.text_format_toolbar)  # formatting on the left, search on the right
    find_bar_layout.addStretch()
    find_bar_layout.addWidget(script_tab.find_bar)
    script_area = QWidget()
    script_area_layout = QVBoxLayout(script_area)
    script_area_layout.setContentsMargins(0, 0, 0, 0)
    script_area_layout.setSpacing(0)
    script_area_layout.addWidget(script_tab.find_bar_row)
    script_area_layout.addWidget(script_tab.view_pages, stretch=1)
    return script_area


def _build_info_row(script_tab: "ScriptTab") -> QHBoxLayout:
    """Below the script: where it comes from, the AI status, the format found, how to switch mode."""
    script_tab.file_name_label = QLabel()
    script_tab.ai_status_label = QLabel()
    script_tab.format_summary_label = QLabel()
    script_tab.edit_hint_label = QLabel()
    script_tab.edit_hint_label.setEnabled(False)  # greyed: a hint, not information
    info_layout = QHBoxLayout()
    info_layout.addWidget(script_tab.file_name_label, stretch=1)
    for info_label in (script_tab.ai_status_label, script_tab.format_summary_label, script_tab.edit_hint_label):
        info_layout.addWidget(info_label)
    return info_layout
