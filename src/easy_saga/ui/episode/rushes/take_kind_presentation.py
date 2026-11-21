"""How takes and their dialogs are shown: the translated name of each kind of take, the label of a dialog."""

from PySide6.QtCore import QCoreApplication

from easy_saga.core.episode.rushes.dialog_matching import DialogLine
from easy_saga.core.episode.rushes.rush_transcript import TakeKind

TAKE_KINDS_IN_MENU_ORDER = (TakeKind.GOOD, TakeKind.BAD, TakeKind.NOT_A_TAKE, TakeKind.IMPROVISATION)
SET_ASIDE_KINDS_IN_MENU_ORDER = (TakeKind.OUTTAKE, TakeKind.BLOOPER)  # after the takes, apart: never takes
ALL_KINDS_IN_MENU_ORDER = TAKE_KINDS_IN_MENU_ORDER + SET_ASIDE_KINDS_IN_MENU_ORDER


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
