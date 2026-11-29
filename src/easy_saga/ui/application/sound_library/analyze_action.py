"""The "Analyze" action of the library's right-click menus (a folder, the chosen sounds), one way."""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMenu


def add_analyze_action(menu: QMenu, is_analysis_available: bool, has_sounds: bool, analyze: Callable[[], None]) -> None:
    """Disabled without the sound models (its tooltip says where to get them) or without sounds to analyze."""
    menu.setToolTipsVisible(True)
    analyze_action = menu.addAction(QCoreApplication.translate("AnalyzeAction", "Analyze"))
    analyze_action.setEnabled(is_analysis_available and has_sounds)
    if not is_analysis_available:
        analyze_action.setToolTip(
            QCoreApplication.translate("AnalyzeAction", "Download the sound models first (Tools ▸ Sound analysis…).")
        )
    analyze_action.triggered.connect(analyze)
