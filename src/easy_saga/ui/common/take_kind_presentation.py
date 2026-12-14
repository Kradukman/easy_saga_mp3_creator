"""How takes and their dialogs are shown: the translated name and the color of each kind of take, the label of a
dialog.

Each kind has a color (by default Good green, Bad red, Improvisation orange, Blooper yellow, Not a take black, Outtake
grey; the user may change them: `ui/common/take_colors.py`, Rushes' colors), shown as a round dot before its name
(`get_take_kind_icon`): a colored text would vanish on one of the themes (black on dark, yellow on light), a dot with
a thin grey outline stays visible on both. No kind: no dot.
"""

from functools import cache

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QIcon

from easy_saga.core.common.text_folding import slice_words
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.color_icons import DOT, build_color_icon
from easy_saga.ui.common.tables.table_column import SEPARATOR, Choice
from easy_saga.ui.common.take_colors import TakeColorFeature, read_take_color

TAKE_KINDS_IN_MENU_ORDER = (TakeKind.GOOD, TakeKind.BAD, TakeKind.NOT_A_TAKE, TakeKind.IMPROVISATION)
SET_ASIDE_KINDS_IN_MENU_ORDER = (TakeKind.OUTTAKE, TakeKind.BLOOPER)  # after the takes, apart: never takes
ALL_KINDS_IN_MENU_ORDER = TAKE_KINDS_IN_MENU_ORDER + SET_ASIDE_KINDS_IN_MENU_ORDER

_DOT_SIZE = 12  # pixels (logical)


def get_take_kind_icon(take_kind: TakeKind | None) -> QIcon:
    """A round dot in the kind's color, as Rushes shows it (an empty icon for no kind)."""
    if take_kind is None:
        return QIcon()
    return _build_dot_icon(read_take_color(take_kind, TakeColorFeature.RUSHES))


@cache
def _build_dot_icon(color_name: str) -> QIcon:  # one icon per color: the tables ask for it at every paint
    return build_color_icon(color_name, _DOT_SIZE, DOT)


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
    """The translated name of a take kind."""
    names = {
        TakeKind.GOOD: QCoreApplication.translate("TakeKind", "Good take"),
        TakeKind.BAD: QCoreApplication.translate("TakeKind", "Bad take"),
        TakeKind.NOT_A_TAKE: QCoreApplication.translate("TakeKind", "Not a take"),
        TakeKind.IMPROVISATION: QCoreApplication.translate("TakeKind", "Improvisation"),
        TakeKind.OUTTAKE: QCoreApplication.translate("TakeKind", "Outtake"),
        TakeKind.BLOOPER: QCoreApplication.translate("TakeKind", "Blooper"),
    }
    return names[take_kind]


def format_dialog_label(dialog_line: DialogLine, part: tuple[int, int] | None = None) -> str:
    """ "JOE: Hello all"; for a take of a part of the dialog, that part only: "JOE (part): Hello Frank." """
    if part is None:
        return f"{dialog_line.speaker}: {dialog_line.text}"
    part_text = slice_words(dialog_line.text, *part)
    return QCoreApplication.translate("TakeKindPresentation", "{0} (part): {1}").format(dialog_line.speaker, part_text)
