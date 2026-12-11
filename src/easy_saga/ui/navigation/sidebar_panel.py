"""The left panel of the main window: the app's logo, fitted to the tree's width, above the project tree.

Its home is what the splitter holds and what View ▸ Project tree shows or hides, so the logo goes with the tree.
"""

from PySide6.QtWidgets import QVBoxLayout

from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.scaled_image_label import APP_LOGO_PATH, ScaledImageLabel
from easy_saga.ui.navigation.navigation_sidebar import NavigationSidebar


class SidebarPanel(DockableArea):
    """The left panel of the main window: the app's logo above the project tree."""

    def __init__(self, sidebar: NavigationSidebar) -> None:
        super().__init__("tree")
        self.logo_label = ScaledImageLabel(APP_LOGO_PATH)
        self.logo_label.setAccessibleName("Easy Saga Creator")  # the app's name: not translated
        panel_layout = QVBoxLayout(self.area_body)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(0)
        panel_layout.addWidget(self.logo_label)
        panel_layout.addWidget(sidebar, stretch=1)
