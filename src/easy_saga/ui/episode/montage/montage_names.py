"""The names the montage writes in a Reaper project (folders, tracks), in the user's language.

Used to write a montage (Before tab) and to recognize its take folders when tidying a project (Ongoing tab). They are
translated in the Before tab's context, where they were first written.
"""

from PySide6.QtCore import QCoreApplication

from easy_saga.core.episode.montage.montage_model import MontageNames


def build_montage_names() -> MontageNames:
    """The translated names the montage writes in the Reaper project (takes, tracks, folders)."""
    return MontageNames(
        good_take=QCoreApplication.translate("MontageTab", "Good take"),
        bad_take=QCoreApplication.translate("MontageTab", "Bad take"),
        improvisation=QCoreApplication.translate("MontageTab", "Improvisation"),
        good_label=QCoreApplication.translate("MontageTab", "Good"),
        bad_label=QCoreApplication.translate("MontageTab", "Bad"),
        improvisation_label=QCoreApplication.translate("MontageTab", "Improvisation"),
        not_a_take_label=QCoreApplication.translate("MontageTab", "Not a take"),
        outtake_label=QCoreApplication.translate("MontageTab", "Outtake"),
        blooper_label=QCoreApplication.translate("MontageTab", "Blooper"),
        normal_voice=QCoreApplication.translate("MontageTab", "Normal voice"),
        characters=QCoreApplication.translate("MontageTab", "Characters"),
        sound_design=QCoreApplication.translate("MontageTab", "Sound design"),
        sound=QCoreApplication.translate("MontageTab", "Sound"),
        ambiance=QCoreApplication.translate("MontageTab", "ambiance"),
    )
