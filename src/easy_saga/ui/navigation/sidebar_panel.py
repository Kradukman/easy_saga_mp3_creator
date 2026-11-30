"""The left panel of the main window: the app's logo, fitted to the tree's width, above the project tree.

The panel is what the splitter holds and what View ▸ Project tree shows or hides, so the logo goes with the tree.
"""

from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.ui.common.scaled_image_label import APP_LOGO_PATH, ScaledImageLabel
from easy_saga.ui.navigation.navigation_sidebar import NavigationSidebar


class SidebarPanel(QWidget):
    def __init__(self, sidebar: NavigationSidebar) -> None:
        super().__init__()
        self.logo_label = ScaledImageLabel(APP_LOGO_PATH)
        self.logo_label.setAccessibleName("Easy Saga Creator")  # the app's name: not translated
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(0)
        panel_layout.addWidget(self.logo_label)
        panel_layout.addWidget(sidebar, stretch=1)
