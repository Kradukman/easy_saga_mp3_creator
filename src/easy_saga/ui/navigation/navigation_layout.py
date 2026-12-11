"""Which elements the project tree shows, and where the others are: as tabs, or hidden.

Each element has one placement (tree, tab or hidden), the same for every episode:
- project pages (Characters, Actors): in the tree or hidden;
- episode sections (Script, Rushes, Montage): tabs of the episode page, or nodes under each episode;
- the episode's scenes: nodes under the episode (or its Script node), or hidden;
- the Script lists (Dialog, Sound design, To check…): view buttons of the Script tab ("tab"), tree nodes,
  or hidden.
The layout is an app setting (QSettings, one for every project). Page keys of the tree nodes are built
and read here too.
"""

import json
from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import QCoreApplication, QSettings

from easy_saga.ui.common.navigation_element_drag import (
    LIST_KEY_PREFIX,
    SECTION_KEY_PREFIX,
    build_list_key,
    build_section_key,
)
from easy_saga.ui.episode.episode_page import (
    FINISH_SECTION,
    MONTAGE_SECTION,
    RUSHES_SECTION,
    SCRIPT_SECTION,
    SOUND_DESIGN_SECTION,
)
from easy_saga.ui.episode.script.script_view_selector import SCRIPT_VIEW, VIEW_KEYS


class Placement(Enum):
    """Where a navigation element is: in the tree, as a tab, or hidden."""

    TREE = "tree"
    TAB = "tab"
    HIDDEN = "hidden"


PROJECT_LEVEL, EPISODE_LEVEL, SCRIPT_LEVEL = "project", "episode", "script"
CHARACTERS_PAGE_KEY = "project_characters"
ACTORS_PAGE_KEY = "project_actors"
SCRIPT_SECTION_KEY = build_section_key(SCRIPT_SECTION)
RUSHES_SECTION_KEY = build_section_key(RUSHES_SECTION)
SOUND_DESIGN_SECTION_KEY = build_section_key(SOUND_DESIGN_SECTION)
MONTAGE_SECTION_KEY = build_section_key(MONTAGE_SECTION)
FINISH_SECTION_KEY = build_section_key(FINISH_SECTION)
SECTION_KEYS = (
    SCRIPT_SECTION_KEY,
    RUSHES_SECTION_KEY,
    SOUND_DESIGN_SECTION_KEY,
    MONTAGE_SECTION_KEY,
    FINISH_SECTION_KEY,
)
SCENES_ELEMENT_KEY = "scenes"
EPISODE_KEY_PREFIX = "episode:"
_SCENE_KEY_PREFIX = "scene:"
_SUB_KEY_SEPARATOR = "/"
_LAYOUT_SETTING = "navigation/layout"


@dataclass(frozen=True)
class NavigationElement:
    """An element the user can place: its key, its level, where it may go and where it goes by default."""

    key: str
    level: str
    allowed: tuple[Placement, ...]
    default: Placement


def get_list_view_key(element_key: str) -> str | None:
    """The view key of a Script list element, None for another element."""
    return element_key[len(LIST_KEY_PREFIX) :] if element_key.startswith(LIST_KEY_PREFIX) else None


def get_section(element_key: str) -> str | None:
    """The episode section ("rushes") of a section element ("section:rushes"), None for another element."""
    return element_key[len(SECTION_KEY_PREFIX) :] if element_key.startswith(SECTION_KEY_PREFIX) else None


_TREE_OR_HIDDEN = (Placement.TREE, Placement.HIDDEN)
_ANYWHERE = (Placement.TAB, Placement.TREE, Placement.HIDDEN)
# Every element, in tree order.
NAVIGATION_ELEMENTS = (
    NavigationElement(CHARACTERS_PAGE_KEY, PROJECT_LEVEL, _TREE_OR_HIDDEN, Placement.TREE),
    NavigationElement(ACTORS_PAGE_KEY, PROJECT_LEVEL, _TREE_OR_HIDDEN, Placement.TREE),
    # The script is the heart of an episode: it can move, not disappear.
    NavigationElement(SCRIPT_SECTION_KEY, EPISODE_LEVEL, (Placement.TAB, Placement.TREE), Placement.TAB),
    NavigationElement(RUSHES_SECTION_KEY, EPISODE_LEVEL, _ANYWHERE, Placement.TAB),
    NavigationElement(SOUND_DESIGN_SECTION_KEY, EPISODE_LEVEL, _ANYWHERE, Placement.TAB),
    NavigationElement(MONTAGE_SECTION_KEY, EPISODE_LEVEL, _ANYWHERE, Placement.TAB),
    NavigationElement(FINISH_SECTION_KEY, EPISODE_LEVEL, _ANYWHERE, Placement.TAB),
    NavigationElement(SCENES_ELEMENT_KEY, SCRIPT_LEVEL, _TREE_OR_HIDDEN, Placement.HIDDEN),
    *(
        NavigationElement(build_list_key(view_key), SCRIPT_LEVEL, _ANYWHERE, Placement.TAB)
        for view_key in VIEW_KEYS
        if view_key != SCRIPT_VIEW
    ),
)
_ELEMENTS_BY_KEY = {element.key: element for element in NAVIGATION_ELEMENTS}


def get_navigation_element(element_key: str) -> NavigationElement:
    """The navigation element of that key."""
    return _ELEMENTS_BY_KEY[element_key]


def get_element_title(element_key: str) -> str:
    """The element's name in the current language (tree nodes, menus, Customize tree dialog)."""
    titles = {
        CHARACTERS_PAGE_KEY: QCoreApplication.translate("NavigationLayout", "Characters"),
        ACTORS_PAGE_KEY: QCoreApplication.translate("NavigationLayout", "Actors"),
        SCRIPT_SECTION_KEY: QCoreApplication.translate("NavigationLayout", "Script"),
        RUSHES_SECTION_KEY: QCoreApplication.translate("NavigationLayout", "Rushes"),
        SOUND_DESIGN_SECTION_KEY: QCoreApplication.translate("NavigationLayout", "Sound design"),
        MONTAGE_SECTION_KEY: QCoreApplication.translate("NavigationLayout", "Edit and Mix"),
        FINISH_SECTION_KEY: QCoreApplication.translate("NavigationLayout", "Finish"),
        SCENES_ELEMENT_KEY: QCoreApplication.translate("NavigationLayout", "Scenes"),
        build_list_key("scene"): QCoreApplication.translate("NavigationLayout", "Scene list"),
        build_list_key("character"): QCoreApplication.translate("NavigationLayout", "Characters of the episode"),
        build_list_key("dialog"): QCoreApplication.translate("NavigationLayout", "Dialog"),
        build_list_key("indication"): QCoreApplication.translate("NavigationLayout", "Indications"),
        build_list_key("sound_design"): QCoreApplication.translate("NavigationLayout", "Sound design"),
        build_list_key("music"): QCoreApplication.translate("NavigationLayout", "Music"),
        build_list_key("place"): QCoreApplication.translate("NavigationLayout", "Places"),
        build_list_key("note"): QCoreApplication.translate("NavigationLayout", "Notes"),
        build_list_key("to_check"): QCoreApplication.translate("NavigationLayout", "To check"),
    }
    return titles.get(element_key, element_key)


class NavigationLayout:
    """The placement of every element (immutable: changes give a new layout)."""

    def __init__(self, placements: dict[str, Placement] | None = None) -> None:
        self._placements = {element.key: element.default for element in NAVIGATION_ELEMENTS}
        for element_key, placement in (placements or {}).items():
            if element_key in _ELEMENTS_BY_KEY and placement in _ELEMENTS_BY_KEY[element_key].allowed:
                self._placements[element_key] = placement

    def __eq__(self, other: object) -> bool:
        return isinstance(other, NavigationLayout) and self._placements == other._placements

    def get_placement(self, element_key: str) -> Placement:
        """Where the element is."""
        return self._placements[element_key]

    def is_in(self, element_key: str, placement: Placement) -> bool:
        """True when the element is at that placement."""
        return self._placements[element_key] == placement

    def with_placement(self, element_key: str, placement: Placement) -> "NavigationLayout":
        """The same layout with this element moved. Raises ValueError for a placement it does not allow."""
        if placement not in get_navigation_element(element_key).allowed:
            raise ValueError(f"{element_key} cannot be placed in {placement.value}")
        return NavigationLayout({**self._placements, element_key: placement})

    def list_keys_in(self, placement: Placement, level: str | None = None) -> list[str]:
        """Element keys with this placement (of one level, if given), in tree order."""
        return [
            element.key
            for element in NAVIGATION_ELEMENTS
            if self._placements[element.key] == placement and (level is None or element.level == level)
        ]

    def to_json(self) -> str:
        """The layout as JSON text, saved between sessions."""
        return json.dumps({element_key: placement.value for element_key, placement in self._placements.items()})

    @classmethod
    def from_json(cls, layout_json: str) -> "NavigationLayout":
        """The saved layout; unknown elements or values are left at their default (bad JSON: the default)."""
        try:
            saved_placements = json.loads(layout_json)
            placements = {
                _RENAMED_ELEMENT_KEYS.get(key, key): Placement(value)
                for key, value in saved_placements.items()
                if value in _PLACEMENT_VALUES
            }
        except (ValueError, TypeError, AttributeError):
            return cls()
        return cls(placements)


_PLACEMENT_VALUES = {placement.value for placement in Placement}
# Keys saved before chapters were renamed scenes -> their current key.
_RENAMED_ELEMENT_KEYS = {"chapters": SCENES_ELEMENT_KEY, build_list_key("chapter"): build_list_key("scene")}
DEFAULT_NAVIGATION_LAYOUT = NavigationLayout()


def load_navigation_layout() -> NavigationLayout:
    """The saved layout, or the default one."""
    saved_json = QSettings().value(_LAYOUT_SETTING)
    return NavigationLayout.from_json(saved_json) if isinstance(saved_json, str) else NavigationLayout()


def save_navigation_layout(layout: NavigationLayout) -> None:
    """Save the layout."""
    QSettings().setValue(_LAYOUT_SETTING, layout.to_json())


# ----- Page keys of the tree nodes ----------------------------------------------


def build_episode_page_key(episode_id: str) -> str:
    """Page key of an episode ("episode:ep_7f3a")."""
    return EPISODE_KEY_PREFIX + episode_id


def build_episode_element_page_key(episode_id: str, element_key: str) -> str:
    """Page key of a section or list node of an episode ("episode:ep_7f3a/section:rushes")."""
    return build_episode_page_key(episode_id) + _SUB_KEY_SEPARATOR + element_key


def build_scene_page_key(episode_id: str, line_index: int) -> str:
    """Page key of a scene node ("episode:ep_7f3a/scene:12")."""
    return build_episode_page_key(episode_id) + _SUB_KEY_SEPARATOR + _SCENE_KEY_PREFIX + str(line_index)


def get_episode_id(page_key: str) -> str | None:
    """The episode of an episode page key (or of one of its nodes), None for another page."""
    episode_key = page_key.split(_SUB_KEY_SEPARATOR, 1)[0]
    return episode_key[len(EPISODE_KEY_PREFIX) :] if episode_key.startswith(EPISODE_KEY_PREFIX) else None


def parse_episode_page_key(page_key: str) -> tuple[str, str, int | None] | None:
    """(episode id, element key, scene line) of an episode page key; None for another page.

    The element key is "" for the episode itself and SCENES_ELEMENT_KEY (with its line) for a scene.
    """
    episode_id = get_episode_id(page_key)
    if episode_id is None:
        return None
    sub_key = page_key.split(_SUB_KEY_SEPARATOR, 1)[1] if _SUB_KEY_SEPARATOR in page_key else ""
    if sub_key.startswith(_SCENE_KEY_PREFIX) and sub_key[len(_SCENE_KEY_PREFIX) :].isdigit():
        return episode_id, SCENES_ELEMENT_KEY, int(sub_key[len(_SCENE_KEY_PREFIX) :])
    return episode_id, sub_key, None
