"""Small color icons, drawn one way for the whole app: sharp on high-density screens, outlined so a light or dark
color stays visible on any background, made once per color and shape.

Squares: the highlight colors (`highlight_colors.py`), the line-type colors (`line_type_presentation.py`), the
characters' completeness marks; dots: the kinds of take (`take_kind_presentation.py`); `build_empty_icon` keeps rows
aligned where no color is shown. A `symbol` (✓, !, ✗) is drawn on the color when the theme asks for it
(`marks_with_symbols`): its meaning is then never told by the color alone.
"""

from functools import cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap

SQUARE, DOT = "square", "dot"
_OUTLINE_COLOR = "#808080"  # mid grey: seen around dark colors on dark, around light colors on light
_DEFAULT_SIZE = 16
_SYMBOL_HEIGHT_SHARE = 0.8  # of the square
_LIGHT_COLOR_LIGHTNESS = 0.55  # from it, a symbol is black (else white)


def build_color_icon(
    color: str, size: int = _DEFAULT_SIZE, shape: str = SQUARE, is_outlined: bool = True, symbol: str = ""
) -> QIcon:
    """A `size`-pixel square or dot of `color` ("#rrggbb", or "transparent" for an empty outline), with `symbol` on
    it in black or white, whichever reads better on the color."""
    return _build_color_icon(color, size, shape, is_outlined, symbol)


@cache
def _build_color_icon(color: str, size: int, shape: str, is_outlined: bool, symbol: str = "") -> QIcon:
    pixel_ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
    icon_pixmap = QPixmap(round(size * pixel_ratio), round(size * pixel_ratio))
    icon_pixmap.setDevicePixelRatio(pixel_ratio)
    icon_pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon_pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(_OUTLINE_COLOR), 1) if is_outlined else Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    margin = 1.5 if shape == DOT else 0.5
    shape_rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    if shape == DOT:
        painter.drawEllipse(shape_rect)
    else:
        painter.drawRect(shape_rect)
    if symbol:
        _draw_symbol(painter, shape_rect, QColor(color), symbol)
    painter.end()
    color_icon = QIcon(icon_pixmap)
    color_icon.addPixmap(icon_pixmap, QIcon.Mode.Selected)  # some styles would tint it in a selected row
    return color_icon


def _draw_symbol(painter: QPainter, shape_rect: QRectF, color: QColor, symbol: str) -> None:
    """The symbol in bold, centred, black on a light color and white on a dark one."""
    symbol_font = painter.font()
    symbol_font.setBold(True)
    symbol_font.setPixelSize(max(round(shape_rect.height() * _SYMBOL_HEIGHT_SHARE), 1))
    painter.setFont(symbol_font)
    painter.setPen(QColor("#000000" if color.lightnessF() >= _LIGHT_COLOR_LIGHTNESS else "#ffffff"))
    painter.drawText(shape_rect, Qt.AlignmentFlag.AlignCenter, symbol)


def build_empty_icon(size: int = _DEFAULT_SIZE) -> QIcon:
    """A transparent icon: names stay aligned whether a color is shown or not."""
    return _build_color_icon("transparent", size, SQUARE, False)
