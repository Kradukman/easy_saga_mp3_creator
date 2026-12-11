"""A picture that fits the width it is given (the app's logo above the project tree): scaled down keeping its
proportions, scaled again when its panel is resized (a splitter drag), sharp on HiDPI screens.

Its height follows its width (`heightForWidth`, no empty band), capped to a part of the window's height so a wide
panel never pushes what is below it off screen; when capped, the picture is narrower and centered. It never forces a
minimum width: the user can shrink its panel freely.
"""

import math
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap, QResizeEvent
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

APP_LOGO_PATH = Path(__file__).parent / "images" / "app_logo.jpg"
DEFAULT_MAX_HEIGHT_RATIO = 1 / 3  # of the window's height


class ScaledImageLabel(QLabel):
    """A picture fitting the width it is given, keeping its proportions, sharp on HiDPI screens."""

    def __init__(
        self, image_path: Path, max_height_ratio: float = DEFAULT_MAX_HEIGHT_RATIO, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._source_pixmap = QPixmap(str(image_path))  # loaded once, scaled from it at each resize
        self._max_height_ratio = max_height_ratio
        self._scaled_size = QSize()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        size_policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        size_policy.setHeightForWidth(True)
        self.setSizePolicy(size_policy)

    def hasHeightForWidth(self) -> bool:
        return not self._source_pixmap.isNull()

    def heightForWidth(self, width: int) -> int:
        if self._source_pixmap.isNull() or width <= 0:
            return 0
        # rounded up: fitting the picture in this height then gives back the whole width
        natural_height = math.ceil(width * self._source_pixmap.height() / self._source_pixmap.width())
        return min(natural_height, self._get_max_height())

    def sizeHint(self) -> QSize:
        return QSize(self.width(), self.heightForWidth(self.width()))

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 0)

    def get_shown_size(self) -> QSize:
        """The size the picture is drawn at (in device-independent pixels)."""
        return QSize(self._scaled_size)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._rescale()

    def _get_max_height(self) -> int:
        window_height = self.window().height() if self.window() is not self else self.height()
        return max(1, round(window_height * self._max_height_ratio))

    def _rescale(self) -> None:
        """Fit the picture in the label's width and the capped height, keeping its proportions."""
        if self._source_pixmap.isNull() or self.width() <= 0:
            return
        bounds = QSize(self.width(), self.heightForWidth(self.width()))
        target_size = self._source_pixmap.size().scaled(bounds, Qt.AspectRatioMode.KeepAspectRatio)
        if target_size == self._scaled_size:
            return  # same size: nothing to redraw (a splitter drag along the other axis)
        self._scaled_size = target_size
        pixel_ratio = self.devicePixelRatioF()
        scaled_pixmap = self._source_pixmap.scaled(
            target_size * pixel_ratio, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        scaled_pixmap.setDevicePixelRatio(pixel_ratio)
        self.setPixmap(scaled_pixmap)
