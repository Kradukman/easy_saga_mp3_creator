"""The widgets of the Script tab and how they are laid out (like Qt Designer's `setupUi`).

`build_script_tab_widgets(script_tab)` creates the widgets as attributes of the tab and lays them out; it
connects nothing. The tab and its collaborators wire them.

    view buttons (view_selector)
    tools row: ☰ (navigator_button) + editor toolbar ........ 🔍 (find_button)
    format row: "Apply to" + formatting toolbar (while editing)
    navigator | view_pages: editor, original text, Characters view, list page (search + table)
              |   + the find panel floating over their top right (on demand)
    The toolbar rows are above the navigator splitter: they never limit how wide the navigator can be.
    info row: file name, AI status, format summary, edit hint
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSplitter, QToolButton, QVBoxLayout, QWidget

from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.episode.script.script_pages import ScriptPages, ScriptTextArea
from easy_saga.ui.common.flow_layout import FlowLayout, build_control_group
from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme import spacing
from easy_saga.core.episode.script.loading.script_loader import SUPPORTED_SCRIPT_EXTENSIONS
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.episode.script.character_review.character_overview import CharacterOverview
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.editor.script_editor_toolbar import ScriptEditorToolbar
from easy_saga.ui.episode.script.editor.text_format_toolbar import TextFormatToolbar
from easy_saga.ui.episode.script.format_scope_choice import FormatScopeChoice
from easy_saga.ui.episode.script.line_dictation import LineDictation
from easy_saga.ui.episode.script.live_typing import LiveTyping
from easy_saga.ui.episode.script.script_dictation import ScriptDictation
from easy_saga.ui.episode.script.playhead_follow import attach_playhead_follow
from easy_saga.ui.episode.script.script_find_bar import ScriptFindBar
from easy_saga.ui.episode.script.script_highlighter import ScriptHighlighter
from easy_saga.ui.episode.script.script_navigator import ScriptNavigator
from easy_saga.ui.episode.script.script_occurrence_table import ScriptOccurrenceTable
from easy_saga.ui.episode.script.script_text_view import ScriptTextView
from easy_saga.ui.episode.script.script_view_selector import ScriptViewSelector

if TYPE_CHECKING:
    from easy_saga.ui.episode.script.script_tab import ScriptTab


def build_script_tab_widgets(script_tab: "ScriptTab", selection: EpisodeSelection) -> None:
    """Create the tab's widgets (its attributes) and lay them out; `selection`: what is chosen in the episode."""
    script_tab.selection = selection
    _build_texts(script_tab)
    _build_tools(script_tab)
    _build_lists(script_tab)
    script_tab.text_area = ScriptTextArea(script_tab.script_editor, script_tab.script_text_view)
    # The full script, the characters view, or the list page.
    script_tab.view_pages = ScriptPages(script_tab.text_area)
    for view_page in (script_tab.text_area, script_tab.character_overview, script_tab.occurrence_page):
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
    script_page_layout.setSpacing(0)
    script_page_layout.addWidget(script_tab.view_selector)
    # Above the splitter, so the navigator starts at the same height as the script text.
    script_page_layout.addWidget(script_tab.script_tools_row)
    script_page_layout.addWidget(script_tab.format_row)
    script_page_layout.addWidget(script_tab.navigator_splitter, stretch=1)
    main_layout = QVBoxLayout(script_tab.area_body)
    main_layout.setContentsMargins(0, 0, 0, 0)
    main_layout.setSpacing(0)
    main_layout.addWidget(script_tab.script_page, stretch=1)
    main_layout.addWidget(_build_info_row(script_tab))
    script_tab.playhead_follow = attach_playhead_follow(script_tab)  # Reaper's playhead followed in the script


def retranslate_script_tab_widgets(script_tab: "ScriptTab") -> None:
    """The fixed texts of the tab's widgets in the current language (like Qt Designer's `retranslateUi`).

    They keep the ScriptTab context of the translations.
    """
    script_tab.show_original_action.setText(QCoreApplication.translate("ScriptTab", "Show original"))
    script_tab.script_editor.setAccessibleName(QCoreApplication.translate("ScriptTab", "Script"))
    script_tab.occurrence_table.setAccessibleName(QCoreApplication.translate("ScriptTab", "Lines of the list"))
    if not script_tab.list_search_field.placeholderText():  # the list shown gives its own placeholder later
        script_tab.list_search_field.setAccessibleName(QCoreApplication.translate("ScriptTab", "Search the list"))
    script_tab.navigator_button.setToolTip(
        QCoreApplication.translate("ScriptTab", "Show or hide the navigator: scenes and characters")
    )
    find_keys = QKeySequence(QKeySequence.StandardKey.Find).toString(QKeySequence.SequenceFormat.NativeText)
    script_tab.format_scope_label.setText(QCoreApplication.translate("ScriptTab", "Apply to:"))
    find_tooltip = QCoreApplication.translate("ScriptTab", "Find in the script ({0})").format(find_keys)
    script_tab.find_button.setToolTip(find_tooltip)
    script_tab.find_bar.search_field.setToolTip(find_tooltip)
    script_tab.script_editor.setPlaceholderText(
        QCoreApplication.translate(
            "ScriptTab",
            "Type your script here: Return goes from character to dialog and back, Tab changes the line type.\n\n"
            "Or drop script files here ({0}): each one becomes an episode.",
        ).format(", ".join(SUPPORTED_SCRIPT_EXTENSIONS))
    )


def _build_texts(script_tab: "ScriptTab") -> None:
    """The editor (default) and the original text colored by type."""
    script_tab.script_editor = ScriptEditor()
    script_tab.script_text_view = ScriptTextView()
    script_tab.script_highlighter = ScriptHighlighter(script_tab.script_text_view.document())
    script_tab.show_original_action = QAction(script_tab, checkable=True)
    script_tab.script_editor.set_read_only_menu_actions([script_tab.show_original_action])


def _build_tools(script_tab: "ScriptTab") -> None:
    """The view buttons, the ☰ and 🔍 buttons, the editor and formatting toolbars, the find panel and Cmd+F."""
    script_tab.view_selector = ScriptViewSelector()
    script_tab.navigator_button = QToolButton(checkable=True, checked=True, autoRaise=True)
    script_tab.navigator_button.setText("☰")
    script_tab.editor_toolbar = ScriptEditorToolbar()
    script_tab.script_editor.set_script_font(script_tab.editor_toolbar.get_script_font())
    script_tab.text_format_toolbar = TextFormatToolbar()
    script_tab.format_scope_choice = FormatScopeChoice()  # "Apply to": where the toolbar's formats go
    script_tab.format_tools = (script_tab.text_format_toolbar, script_tab.format_scope_choice)
    script_tab.find_bar = ScriptFindBar()
    script_tab.find_action = QAction(script_tab)
    script_tab.find_action.setShortcut(QKeySequence.StandardKey.Find)
    script_tab.find_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    script_tab.addAction(script_tab.find_action)
    find_bar = script_tab.find_bar
    script_tab.addActions([find_bar.next_match_action, find_bar.previous_match_action, find_bar.replace_action])
    script_tab.script_tools_row = _build_toolbar_frame()
    tools_layout = QHBoxLayout(script_tab.script_tools_row)
    spacing.apply_toolbar_margins(tools_layout)
    tools_layout.addWidget(script_tab.navigator_button)
    tools_layout.addWidget(script_tab.editor_toolbar, stretch=1)
    tools_layout.addStretch()  # keeps the ☰ on the left when the editor toolbar is hidden
    script_tab.dictation = ScriptDictation(script_tab.script_editor)  # Livetyping and the dictation of one line
    script_tab.live_typing = LiveTyping(script_tab.dictation)  # shown while editing (`update_tools_visibility`)
    script_tab.line_dictation = LineDictation(script_tab.dictation, script_tab.script_editor)
    tools_layout.addWidget(script_tab.live_typing)
    script_tab.find_button = QToolButton(autoRaise=True)
    script_tab.find_button.setText("🔍")
    tools_layout.addWidget(script_tab.find_button)
    script_tab.format_row = _build_toolbar_frame()
    format_layout = QHBoxLayout(script_tab.format_row)
    spacing.apply_toolbar_margins(format_layout)
    script_tab.format_scope_label = QLabel()
    style_state.set_text_role(script_tab.format_scope_label, "muted")
    apply_to_group = build_control_group(script_tab.format_scope_label, script_tab.format_scope_choice)
    script_tab.text_format_toolbar.add_leading_group(apply_to_group)  # wraps with the formatting buttons
    format_layout.addWidget(script_tab.text_format_toolbar)


def _build_lists(script_tab: "ScriptTab") -> None:
    """The Characters view, and the list tabs (Scenes, Dialog…): a search field above one shared table."""
    script_tab.character_overview = CharacterOverview(script_tab.selection)
    script_tab.occurrence_table = ScriptOccurrenceTable()
    script_tab.occurrence_table.lines_selected.connect(
        lambda line_indexes: _choose_lines_of_list_rows(script_tab.selection, line_indexes)
    )
    script_tab.list_search_field = SearchField()
    script_tab.occurrence_page = DockableArea("script.lists", has_title_bar=False)
    occurrence_layout = QVBoxLayout(script_tab.occurrence_page.area_body)
    spacing.apply_page_margins(occurrence_layout)
    occurrence_layout.addWidget(script_tab.list_search_field)
    occurrence_layout.addWidget(script_tab.occurrence_table, stretch=1)


def _choose_lines_of_list_rows(selection: EpisodeSelection, line_indexes: list[int]) -> None:
    """The rows selected in a list (Dialog, Sound design…): their dialogs and sounds; none: nothing changes."""
    selection.choose_lines(selection.find_dialogs_at(line_indexes), selection.find_cues_at(line_indexes))


def _build_script_area(script_tab: "ScriptTab") -> QWidget:
    """Right of the navigator: the chosen view, with the find panel floating over its top right."""
    script_tab.script_area = QWidget()
    script_area_layout = QVBoxLayout(script_tab.script_area)
    script_area_layout.setContentsMargins(0, 0, 0, 0)
    script_area_layout.addWidget(script_tab.view_pages)
    script_tab.find_bar.place_over(script_tab.text_area.area_body)
    return script_tab.script_area


def _build_toolbar_frame() -> QFrame:
    """A toolbar row: its own background and a line below (role "toolbar" in the theme)."""
    toolbar_frame = QFrame()
    style_state.set_style_role(toolbar_frame, "toolbar")
    return toolbar_frame


def _build_info_row(script_tab: "ScriptTab") -> QWidget:
    """Below the script: where it comes from, the AI status, the format found, how to switch mode."""
    script_tab.file_name_label = QLabel()
    script_tab.ai_status_label = QLabel()
    script_tab.format_summary_label = QLabel()
    script_tab.edit_hint_label = QLabel()
    script_tab.edit_hint_label.setEnabled(False)  # greyed: a hint, not information
    for secondary_label in (script_tab.file_name_label, script_tab.format_summary_label):
        style_state.set_text_role(secondary_label, "muted")
    info_row = QWidget()
    info_layout = FlowLayout(info_row, spacing.SPACING_L, spacing.SPACING_XS)  # wraps when narrow
    info_layout.setContentsMargins(spacing.SPACING_S, spacing.SPACING_XS, spacing.SPACING_S, spacing.SPACING_XS)
    for info_label in (
        script_tab.file_name_label,
        script_tab.ai_status_label,
        script_tab.format_summary_label,
        script_tab.edit_hint_label,
    ):
        info_layout.addWidget(info_label)
    return info_row
