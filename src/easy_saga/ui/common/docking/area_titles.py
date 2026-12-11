"""The translated name of every area (its title bar, its tab, its window, the View menu)."""

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication

_TITLES = {
    "tree": QT_TRANSLATE_NOOP("AreaTitles", "Project tree"),
    "characters": QT_TRANSLATE_NOOP("AreaTitles", "Project characters"),
    "characters.list": QT_TRANSLATE_NOOP("AreaTitles", "Character list"),
    "characters.details": QT_TRANSLATE_NOOP("AreaTitles", "Character details"),
    "actors": QT_TRANSLATE_NOOP("AreaTitles", "Actors"),
    "actors.list": QT_TRANSLATE_NOOP("AreaTitles", "Actor list"),
    "actors.card": QT_TRANSLATE_NOOP("AreaTitles", "Actor card"),
    "script": QT_TRANSLATE_NOOP("AreaTitles", "Script"),
    "script.scenes": QT_TRANSLATE_NOOP("AreaTitles", "Scenes"),
    "script.highlight": QT_TRANSLATE_NOOP("AreaTitles", "Characters"),
    "script.text": QT_TRANSLATE_NOOP("AreaTitles", "Script text"),
    "script.lists": QT_TRANSLATE_NOOP("AreaTitles", "Script lists"),
    "script.characters": QT_TRANSLATE_NOOP("AreaTitles", "Characters of the script"),
    "script.characters.list": QT_TRANSLATE_NOOP("AreaTitles", "Script characters"),
    "script.characters.lines": QT_TRANSLATE_NOOP("AreaTitles", "Lines of the character"),
    "script.characters.review": QT_TRANSLATE_NOOP("AreaTitles", "To review"),
    "rushes": QT_TRANSLATE_NOOP("AreaTitles", "Rushes"),
    "rushes.files": QT_TRANSLATE_NOOP("AreaTitles", "Rush files"),
    "rushes.characters": QT_TRANSLATE_NOOP("AreaTitles", "Rush characters"),
    "rushes.characters.list": QT_TRANSLATE_NOOP("AreaTitles", "Recorded characters"),
    "rushes.characters.dialogs": QT_TRANSLATE_NOOP("AreaTitles", "Dialogs"),
    "rushes.characters.takes": QT_TRANSLATE_NOOP("AreaTitles", "Takes and sounds"),
    "rushes.takes": QT_TRANSLATE_NOOP("AreaTitles", "Takes"),
    "rushes.takes.table": QT_TRANSLATE_NOOP("AreaTitles", "Takes table"),
    "rushes.takes.player": QT_TRANSLATE_NOOP("AreaTitles", "Take player"),
    "sounds": QT_TRANSLATE_NOOP("AreaTitles", "Sound design"),
    "sounds.cues": QT_TRANSLATE_NOOP("AreaTitles", "Sounds of the script"),
    "sounds.proposals": QT_TRANSLATE_NOOP("AreaTitles", "Takes and sounds"),
    "montage": QT_TRANSLATE_NOOP("AreaTitles", "Edit and Mix"),
    "montage.characters": QT_TRANSLATE_NOOP("AreaTitles", "Edit and Mix ▸ Characters"),
    "montage.characters.list": QT_TRANSLATE_NOOP("AreaTitles", "Edit and Mix ▸ Characters list"),
    "montage.characters.chain": QT_TRANSLATE_NOOP("AreaTitles", "Plugins of a character"),
    "montage.characters.plugins": QT_TRANSLATE_NOOP("AreaTitles", "Plugins"),
    "montage.places": QT_TRANSLATE_NOOP("AreaTitles", "Edit and Mix ▸ Places"),
    "montage.places.list": QT_TRANSLATE_NOOP("AreaTitles", "Edit and Mix ▸ Places list"),
    "montage.places.chain": QT_TRANSLATE_NOOP("AreaTitles", "Plugins of a place"),
    "montage.places.plugins": QT_TRANSLATE_NOOP("AreaTitles", "Plugins for places"),
    "montage.before": QT_TRANSLATE_NOOP("AreaTitles", "Edit and Mix ▸ Before"),
    "montage.ongoing": QT_TRANSLATE_NOOP("AreaTitles", "Edit and Mix ▸ Ongoing"),
    "montage.mapping": QT_TRANSLATE_NOOP("AreaTitles", "Edit and Mix ▸ Mapping"),
    "finish": QT_TRANSLATE_NOOP("AreaTitles", "Finish"),
    "finish.tags": QT_TRANSLATE_NOOP("AreaTitles", "Finish ▸ Tags"),
    "finish.srt": QT_TRANSLATE_NOOP("AreaTitles", "Finish ▸ SRT Analysis"),
    "library.folders": QT_TRANSLATE_NOOP("AreaTitles", "Library folders"),
    "library.sounds": QT_TRANSLATE_NOOP("AreaTitles", "Library sounds"),
    "library.player": QT_TRANSLATE_NOOP("AreaTitles", "Sound player"),
}
AREA_KEYS = frozenset(_TITLES)


def get_area_title(area_key: str) -> str:
    """The translated title of an area."""
    return QCoreApplication.translate("AreaTitles", _TITLES[area_key])
