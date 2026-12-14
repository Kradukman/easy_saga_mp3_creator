"""Where a text of the app is shown, in the user's words, for Language ▸ Edit translations…

The `ui/` folders follow the app's levels (application, project, episode, then each feature), so the folder of the
file that writes a text tells where the user sees it ("Episode ▸ Script ▸ Editor"); the longest matching folder wins.
A text's description is its translator's comment, else the class that writes it, made readable ("Script editor
toolbar").
"""

import re

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication

from easy_saga.i18n.translation_catalog import TranslationEntry

_PLACES_BY_PATH = {
    "ui/": QT_TRANSLATE_NOOP("TranslationPlaces", "Main window"),
    "ui/main_menus.py": QT_TRANSLATE_NOOP("TranslationPlaces", "Menu bar"),
    "ui/navigation/": QT_TRANSLATE_NOOP("TranslationPlaces", "Project tree"),
    "ui/application/": QT_TRANSLATE_NOOP("TranslationPlaces", "Settings and tools"),
    "ui/application/sound_library/": QT_TRANSLATE_NOOP("TranslationPlaces", "Sound library"),
    "ui/project/": QT_TRANSLATE_NOOP("TranslationPlaces", "Project"),
    "ui/project/actors/": QT_TRANSLATE_NOOP("TranslationPlaces", "Project ▸ Actors"),
    "ui/project/characters/": QT_TRANSLATE_NOOP("TranslationPlaces", "Project ▸ Characters"),
    "ui/episode/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode"),
    "ui/episode/script/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Script"),
    "ui/episode/script/editor/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Script ▸ Editor"),
    "ui/episode/script/character_review/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Script ▸ Characters"),
    "ui/episode/rushes/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Rushes"),
    "ui/episode/rushes/characters/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Rushes ▸ Characters"),
    "ui/episode/rushes/takes/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Rushes ▸ Takes"),
    "ui/episode/sound_design/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Sound design"),
    "ui/episode/montage/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Edit and Mix"),
    "ui/episode/finish/": QT_TRANSLATE_NOOP("TranslationPlaces", "Episode ▸ Finish"),
    "ui/common/": QT_TRANSLATE_NOOP("TranslationPlaces", "Several places"),
    "ui/common/docking/": QT_TRANSLATE_NOOP("TranslationPlaces", "Window areas"),
}
_OTHER_PLACE = QT_TRANSLATE_NOOP("TranslationPlaces", "Messages")
_PLACE_SEPARATOR = ", "
_WORD_START_PATTERN = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def describe_place(entry: TranslationEntry) -> str:
    """Where the user sees the text, translated ("Episode ▸ Script, Menu bar" when written in several places)."""
    places = dict.fromkeys(_find_place(file_path) for file_path, _line in entry.locations)
    return _PLACE_SEPARATOR.join(QCoreApplication.translate("TranslationPlaces", place) for place in places)


def describe_code_places(entry: TranslationEntry) -> str:
    """Where the code writes the text, one "file:line" per line (for a tooltip)."""
    return "\n".join(f"{file_path}:{line}" for file_path, line in entry.locations)


def describe_text(entry: TranslationEntry) -> str:
    """What the text is: its translator's comment, else the class that writes it, made readable."""
    if entry.comment:
        return entry.comment
    words = _WORD_START_PATTERN.sub(" ", entry.context.lstrip("_")).split()
    return " ".join([words[0], *(word.lower() for word in words[1:])]) if words else ""


def _find_place(file_path: str) -> str:
    matching_paths = [path for path in _PLACES_BY_PATH if file_path.startswith(path)]
    return _PLACES_BY_PATH[max(matching_paths, key=len)] if matching_paths else _OTHER_PLACE
