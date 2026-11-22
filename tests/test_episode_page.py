"""An episode's page: its sections (Script, Rushes, Montage), their tabs, and the links between them."""

from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.project.project_model import Episode
from easy_saga.ui.common.navigation_element_drag import build_section_key
from easy_saga.ui.episode import episode_page as episode_page_module
from easy_saga.ui.episode.episode_page import MONTAGE_SECTION, EpisodePage
from main_window_fixtures import (
    _build_window,
)


def test_dragging_a_tab_starts_an_element_drag(qtbot, monkeypatch):
    window = _build_window(qtbot)
    episode_page = window.episode_pages.get_current_episode_page()
    started_drags = []
    monkeypatch.setattr(episode_page_module, "start_element_drag", lambda _widget, key: started_drags.append(key))
    tab_bar = episode_page.section_tab_bar
    press_position = QPointF(tab_bar.tabRect(2).center())
    move_position = press_position + QPointF(0, 40)

    for event_type, position, buttons in (
        (QEvent.Type.MouseButtonPress, press_position, Qt.MouseButton.LeftButton),
        (QEvent.Type.MouseMove, move_position, Qt.MouseButton.LeftButton),
    ):
        mouse_event = QMouseEvent(
            event_type, position, position, Qt.MouseButton.LeftButton, buttons, Qt.KeyboardModifier.NoModifier
        )
        episode_page.eventFilter(tab_bar, mouse_event)

    assert started_drags == [build_section_key("montage")]


def test_a_clip_dialog_double_clicked_in_rushes_shows_its_line_in_the_script(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    script_path = tmp_path / "Chapitres.txt"
    script_path.write_text(
        "\n".join(["SEQUENCE 01", "NELI -- Ici.", "JOE -- Oui.", "SEQUENCE 02", "NELI -- Vite."]), encoding="utf-8"
    )
    window.episode_pages.import_script_files([script_path])
    qtbot.waitUntil(lambda: not window.episode_pages.get_script_tab(0).is_empty())
    page = window.episode_pages.get_episode_page(0)
    qtbot.waitUntil(lambda: len(page.script_tab.script_editor.list_element_blocks()) == 5)  # the editor is filled
    page.show_section("rushes")

    page.rushes_tab.script_line_requested.emit(4)  # what a double-click on a clip's dialog asks for

    assert page.section_pages.currentWidget() is page.script_tab
    assert page.script_tab.views.get_current_script_line() == 4


def test_the_episode_page_shows_the_montage_tab_with_its_script_and_rushes(qtbot):
    script_elements = [
        ScriptElement(ScriptElementType.CHARACTER, "JOE"),
        ScriptElement(ScriptElementType.DIALOG, "Hi."),
    ]
    analyzed_script = analyze_script_elements(script_elements, Path("Episode 1.fountain"))
    episode = Episode("e1", "Episode 1", analyzed_script, analyzed_script, is_text_edited=True)
    episode_page = EpisodePage(episode)
    qtbot.addWidget(episode_page)
    episode_page.show_section(MONTAGE_SECTION)
    assert episode_page.section_pages.currentWidget() is episode_page.montage_tab
    assert not episode_page.montage_tab.generate_button.isEnabled()  # no rush yet
