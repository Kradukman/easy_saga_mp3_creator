"""Screenshots of the main screens and dialogs, for every theme in light and dark (see expert-ui-designer).

    .venv/bin/python scripts/screenshot_ui.py <out_dir> [script_file] [--themes studio,classic]

Builds the window offscreen with its own settings (never the user's), imports a script as an episode and saves
<out_dir>/<theme>-<appearance>-<screen>.png. Offscreen Qt has no OS dark mode: "dark" is the theme's dark set.
"""

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QStandardPaths  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCRIPT = REPOSITORY_ROOT / "example" / "scripts" / "edit_ep6_embarquement.txt"
WINDOW_SIZE = (1300, 800)


def main() -> int:
    arguments = _parse_arguments()
    app = QApplication(sys.argv)
    app.setOrganizationName("EasySagaScreenshots")
    app.setApplicationName("Easy Saga Screenshots")
    app_data_folder = Path(tempfile.mkdtemp(prefix="easy_saga_screenshots_"))
    QStandardPaths.writableLocation = lambda _location: str(app_data_folder)  # never the user's files

    from easy_saga.i18n import LanguageManager
    from easy_saga.ui.common.theme import active_theme
    from easy_saga.ui.main_window import MainWindow

    active_theme.apply_saved_theme(app)
    window = MainWindow(LanguageManager())
    window.resize(*WINDOW_SIZE)
    window.show()
    window.episode_pages.import_script_files([arguments.script])
    _wait_until(app, lambda: not window.episode_pages.get_current_script_tab().is_empty())
    arguments.out_dir.mkdir(parents=True, exist_ok=True)
    for theme_id in arguments.themes:
        for appearance in ("light", "dark"):
            active_theme.apply_theme(theme_id, appearance)
            _save_screens(app, window, arguments.out_dir / f"{theme_id}-{appearance}")
    print(f"Screenshots in {arguments.out_dir}")
    return 0


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("script", type=Path, nargs="?", default=DEFAULT_SCRIPT)
    parser.add_argument("--themes", default="studio,classic", type=lambda text: text.split(","))
    return parser.parse_args()


def _save_screens(app: QApplication, window, file_prefix: Path) -> None:
    from easy_saga.ui.episode.script.script_view_selector import CHARACTERS_VIEW, SCRIPT_VIEW
    from easy_saga.ui.navigation.navigation_layout import ACTORS_PAGE_KEY, CHARACTERS_PAGE_KEY

    script_tab = window.episode_pages.get_current_script_tab()
    window.pages_stack.setCurrentWidget(window.episode_pages)
    script_tab.show_view(SCRIPT_VIEW)
    _grab(app, window, file_prefix, "script")
    script_tab.find_bar.show_replace()
    script_tab.find_bar.search_field.setText("embarquer")
    _grab(app, window, file_prefix, "script-find")
    script_tab.find_bar.close_panel()
    script_tab.show_view(CHARACTERS_VIEW)
    _grab(app, window, file_prefix, "script-characters")
    script_tab.show_view(SCRIPT_VIEW)
    window.show_page(CHARACTERS_PAGE_KEY)
    _grab(app, window, file_prefix, "project-characters")
    window.show_page(ACTORS_PAGE_KEY)
    _grab(app, window, file_prefix, "actors")
    window.pages_stack.setCurrentWidget(window.episode_pages)
    _grab_narrow_window(app, window, file_prefix)
    for screen_name, dialog in _build_dialogs(window):
        dialog.show()
        _grab(app, dialog, file_prefix, screen_name)
        dialog.hide()


def _grab_narrow_window(app: QApplication, window, file_prefix: Path) -> None:
    """A small window with a wide project tree: the rows of the Script tab wrap."""
    main_splitter = window.centralWidget()
    window.resize(1000, 700)
    main_splitter.setSizes([420, 580])
    _grab(app, window, file_prefix, "narrow")
    window.resize(*WINDOW_SIZE)


def _build_dialogs(window) -> list[tuple[str, QWidget]]:
    from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT
    from easy_saga.ui.episode.script.editor.page_layout_dialog import PageLayoutDialog
    from easy_saga.ui.episode.script.script_export_dialog import ScriptExportDialog
    from easy_saga.ui.navigation.navigation_layout_dialog import NavigationLayoutDialog

    window.appearance.show_current_choices()
    return [
        ("settings", window.settings_dialog),
        ("ai-analysis", window.ai_analysis_dialog),
        ("export", ScriptExportDialog(["Scene 1", "Scene 2", "Scene 3"], ("ALICE", "BOB"), window)),
        ("page-layout", PageLayoutDialog(US_PODCAST_LAYOUT, can_delete=False, parent=window)),
        ("navigation-layout", NavigationLayoutDialog(window)),
    ]


def _grab(app: QApplication, widget: QWidget, file_prefix: Path, screen_name: str) -> None:
    for _ in range(5):
        app.processEvents()
    widget.grab().save(f"{file_prefix}-{screen_name}.png")


def _wait_until(app: QApplication, condition, timeout_seconds: float = 30) -> None:
    deadline = time.monotonic() + timeout_seconds
    while not condition():
        if time.monotonic() > deadline:
            raise TimeoutError("the script was not analyzed in time")
        app.processEvents()
        time.sleep(0.02)


if __name__ == "__main__":
    sys.exit(main())
