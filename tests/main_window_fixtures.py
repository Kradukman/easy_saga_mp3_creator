"""Fixtures of test_main_window.py, shared with the test files its tests moved to (not tests)."""

from pathlib import Path

from easy_saga.i18n import LanguageManager
from easy_saga.ui.main_window import MainWindow

EPISODE_1_TEXT = "\n".join(
    ["NELI -- Par ici !", "JOE -- Oui.", "NELI -- Vite.", "JOE -- Go.", "NELI -- Allez.", "JOE -- Ok."]
)


EPISODE_2_TEXT = "\n".join(
    ["NELI -- Encore moi.", "KERGAN -- Salut.", "NELI -- Bon.", "KERGAN -- Bien.", "NELI -- Ok.", "KERGAN -- Go."]
)


def _build_window(qtbot) -> MainWindow:
    window = MainWindow(LanguageManager())
    qtbot.addWidget(window)
    return window


def _import_two_episodes(qtbot, window: MainWindow, tmp_path: Path) -> None:
    script_paths = [tmp_path / "Episode 1.txt", tmp_path / "Episode 2.txt"]
    script_paths[0].write_text(EPISODE_1_TEXT, encoding="utf-8")
    script_paths[1].write_text(EPISODE_2_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files(script_paths)
    qtbot.waitUntil(lambda: all(not window.episode_pages.get_script_tab(index).is_empty() for index in range(2)))
    qtbot.waitUntil(lambda: window.characters_tab.characters_model.rowCount() == 3)


SETUP_SCRIPT_TEXT = "\n".join(
    [
        "Jerefa VO -- Bienvenue.",
        "Olrich -- Salut.",
        "Jerefa -- Bonjour.",
        "Olrich -- Ca va ?",
        "Jerefa VO -- Encore moi.",
        "Olrich -- Ok.",
        "Jerefa, essoufflee -- J'arrive.",
        "Olrich -- Bien.",
        "Jerefa, essoufflee -- Ouf.",
    ]
)


TYPO_EPISODE_1_TEXT = "\n".join(
    [
        "Coquelicod -- Bonjour.",
        "Joe -- Salut.",
        "Coquelicod -- Ca va ?",
        "Joe -- Oui.",
        "Coquelicod -- Bien.",
        "Joe -- Ok.",
        "Coquelicot -- Hop.",
    ]
)


TYPO_EPISODE_2_TEXT = "\n".join(["Joe -- Encore.", "Coquelicot -- Me revoila.", "Joe -- Super.", "Momo -- Coucou."] * 2)


def _import_typo_episodes(qtbot, window: MainWindow, tmp_path: Path) -> None:
    script_paths = [tmp_path / "Episode 1.txt", tmp_path / "Episode 2.txt"]
    script_paths[0].write_text(TYPO_EPISODE_1_TEXT, encoding="utf-8")
    script_paths[1].write_text(TYPO_EPISODE_2_TEXT, encoding="utf-8")
    window.episode_pages.import_script_files(script_paths)
    qtbot.waitUntil(lambda: all(not window.episode_pages.get_script_tab(index).is_empty() for index in range(2)))
    qtbot.waitUntil(lambda: window.characters_tab.similar_names_panel.pair_count() > 0)
