"""How takes and their dialogs are shown: the translated name and the color of each kind of take, the label of a
dialog.

Each kind has a color (Good green, Bad red, Improvisation orange, Blooper yellow, Not a take black, Outtake grey),
shown as a round dot before its name (`get_take_kind_icon`): a colored text would vanish on one of the themes (black
on dark, yellow on light), a dot with a thin grey outline stays visible on both. No kind: no dot.
"""

from functools import cache

from PySide6.QtCore import QCoreApplication, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap

from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.tables.table_column import SEPARATOR, Choice

TAKE_KINDS_IN_MENU_ORDER = (TakeKind.GOOD, TakeKind.BAD, TakeKind.NOT_A_TAKE, TakeKind.IMPROVISATION)
SET_ASIDE_KINDS_IN_MENU_ORDER = (TakeKind.OUTTAKE, TakeKind.BLOOPER)  # after the takes, apart: never takes
ALL_KINDS_IN_MENU_ORDER = TAKE_KINDS_IN_MENU_ORDER + SET_ASIDE_KINDS_IN_MENU_ORDER

TAKE_KIND_COLORS = {
    TakeKind.GOOD: "#2e9e44",
    TakeKind.BAD: "#d64541",
    TakeKind.IMPROVISATION: "#f08c00",
    TakeKind.BLOOPER: "#f2c200",
    TakeKind.NOT_A_TAKE: "#000000",
    TakeKind.OUTTAKE: "#9aa0a6",
}
_DOT_SIZE = 12  # pixels (logical)
_DOT_OUTLINE_COLOR = "#808080"  # mid grey: seen around black on dark, around yellow on light


def get_take_kind_icon(take_kind: TakeKind | None) -> QIcon:
    """A round dot in the kind's color (an empty icon for no kind)."""
    return _build_dot_icon(TAKE_KIND_COLORS[take_kind]) if take_kind is not None else QIcon()


@cache
def _build_dot_icon(color_name: str) -> QIcon:
    pixel_ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
    dot_pixmap = QPixmap(round(_DOT_SIZE * pixel_ratio), round(_DOT_SIZE * pixel_ratio))
    dot_pixmap.setDevicePixelRatio(pixel_ratio)
    dot_pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(dot_pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(_DOT_OUTLINE_COLOR), 1))
    painter.setBrush(QColor(color_name))
    painter.drawEllipse(QRectF(1.5, 1.5, _DOT_SIZE - 3, _DOT_SIZE - 3))
    painter.end()
    return QIcon(dot_pixmap)


def list_kind_choices(current_kind: TakeKind | None) -> list[Choice]:
    """The re-assign list of a take's kind, the same in every table: the kinds of take, then those set aside (Outtake,
    Blooper), then No kind; each with its color dot, the current one in bold."""
    choices = [_build_kind_choice(take_kind, current_kind) for take_kind in TAKE_KINDS_IN_MENU_ORDER]
    choices += [
        SEPARATOR,
        *(_build_kind_choice(take_kind, current_kind) for take_kind in SET_ASIDE_KINDS_IN_MENU_ORDER),
    ]
    no_kind_text = QCoreApplication.translate("TakeKind", "No kind")
    no_kind_icon = _build_dot_icon("transparent")  # an empty ring: lined up with the dots, bold when current
    return [*choices, SEPARATOR, Choice(no_kind_text, None, no_kind_icon, is_current=current_kind is None)]


def _build_kind_choice(take_kind: TakeKind, current_kind: TakeKind | None) -> Choice:
    return Choice(
        get_take_kind_name(take_kind), take_kind, get_take_kind_icon(take_kind), is_current=take_kind == current_kind
    )


def get_take_kind_name(take_kind: TakeKind) -> str:
    names = {
        TakeKind.GOOD: QCoreApplication.translate("TakeKind", "Good take"),
        TakeKind.BAD: QCoreApplication.translate("TakeKind", "Bad take"),
        TakeKind.NOT_A_TAKE: QCoreApplication.translate("TakeKind", "Not a take"),
        TakeKind.IMPROVISATION: QCoreApplication.translate("TakeKind", "Improvisation"),
        TakeKind.OUTTAKE: QCoreApplication.translate("TakeKind", "Outtake"),
        TakeKind.BLOOPER: QCoreApplication.translate("TakeKind", "Blooper"),
    }
    return names[take_kind]


def format_dialog_label(dialog_line: DialogLine) -> str:
    """ "JOE: Hello all" """
    return f"{dialog_line.speaker}: {dialog_line.text}"
