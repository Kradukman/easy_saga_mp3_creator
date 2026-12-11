"""Where the areas are (data only, no widgets): the one layout of the app, saved between sessions.

A host shows a tree of areas (`Leaf`, side by side in a `Split`, or in `Tabs`). A host is the home of an area, or a
window. The key of an area is a path ("rushes.takes.table" is a part of "rushes.takes", itself a part of "rushes").
The home of an area always keeps its own leaf, also while the area is elsewhere ("away"): it comes back to the exact
same place. Homes holding only their own area are not stored.
An area with a place in several features has a copy in each (`TWIN_AREAS`): when one is away, the others are not shown.
"""

import json
from dataclasses import dataclass, field, replace
from enum import Enum

_HOME_PREFIX = "home:"
_WINDOW_PREFIX = "window:"
# The same area in several features: away once, away everywhere; back, back everywhere.
TWIN_AREAS = (("rushes.characters.takes", "sounds.proposals"),)


class DropSide(Enum):
    """Where an area lands on the area it is dropped on."""

    LEFT = "left"
    RIGHT = "right"
    ABOVE = "above"
    BELOW = "below"
    TAB = "tab"


_HORIZONTAL_SIDES = (DropSide.LEFT, DropSide.RIGHT)
_SIDES_BEFORE = (DropSide.LEFT, DropSide.ABOVE)


@dataclass(frozen=True)
class Leaf:
    """One area in a layout tree."""

    area_key: str


@dataclass(frozen=True)
class Split:
    """Nodes side by side (horizontal) or one above the other; no sizes: shared equally."""

    is_horizontal: bool
    children: tuple["DockNode", ...]
    sizes: tuple[int, ...] = ()


@dataclass(frozen=True)
class Tabs:
    """Areas merged as tabs, with the one shown."""

    children: tuple["DockNode", ...]
    current_index: int = 0


DockNode = Leaf | Split | Tabs


def build_home_key(area_key: str) -> str:
    """The key of an area's home: where it is when not undocked."""
    return _HOME_PREFIX + area_key


def is_window_key(host_key: str) -> bool:
    """True for the key of a window of undocked areas."""
    return host_key.startswith(_WINDOW_PREFIX)


def is_part_of(area_key: str, whole_key: str) -> bool:
    """True when the area is a part of the other one (at any depth), not the other one itself."""
    return area_key.startswith(whole_key + ".")


def list_copies(area_key: str) -> tuple[str, ...]:
    """The area and its twins, in their order."""
    return next((twin_keys for twin_keys in TWIN_AREAS if area_key in twin_keys), (area_key,))


def list_area_keys(node: DockNode) -> list[str]:
    """The areas of a tree, in order."""
    if isinstance(node, Leaf):
        return [node.area_key]
    return [area_key for child in node.children for area_key in list_area_keys(child)]


def keep_areas(node: DockNode, kept_keys: set[str]) -> DockNode | None:
    """The tree with only these areas (None when none is left): an empty or single-child node disappears."""
    if isinstance(node, Leaf):
        return node if node.area_key in kept_keys else None
    kept = [(index, keep_areas(child, kept_keys)) for index, child in enumerate(node.children)]
    kept = [(index, child) for index, child in kept if child is not None]
    if not kept:
        return None
    if len(kept) == 1:
        return kept[0][1]
    children = tuple(child for _index, child in kept)
    if isinstance(node, Split):
        has_sizes = len(node.sizes) == len(node.children)
        return replace(node, children=children, sizes=tuple(node.sizes[i] for i, _ in kept) if has_sizes else ())
    current_index = next((new for new, (old, _) in enumerate(kept) if old == node.current_index), 0)
    return replace(node, children=children, current_index=current_index)


def has_same_shape(node: DockNode | None, other_node: DockNode | None) -> bool:
    """The same areas arranged the same way, whatever their sizes and the tab shown."""
    if type(node) is not type(other_node):
        return False
    if node is None or isinstance(node, Leaf):
        return node == other_node
    if isinstance(node, Split) and node.is_horizontal != other_node.is_horizontal:
        return False
    return len(node.children) == len(other_node.children) and all(
        map(has_same_shape, node.children, other_node.children)
    )


@dataclass
class DockLayout:
    """Host key -> its tree; window key -> its saved geometry (text)."""

    trees: dict[str, DockNode] = field(default_factory=dict)
    geometries: dict[str, str] = field(default_factory=dict)

    # ----- Reading -----------------------------------------------------------------

    def get_host_key(self, area_key: str) -> str:
        """Where the area is: a window, another area's home, or its own home."""
        home_key = build_home_key(area_key)
        for host_key, tree in self.trees.items():
            if host_key != home_key and area_key in list_area_keys(tree):
                return host_key
        return home_key

    def is_away(self, area_key: str) -> bool:
        """True when the area is away from its home."""
        return self.get_host_key(area_key) != build_home_key(area_key)

    def get_away_copy(self, area_key: str) -> str | None:
        """The copy of this area that is away (itself, or its twin), None when they are all at home."""
        return next((copy_key for copy_key in list_copies(area_key) if self.is_away(copy_key)), None)

    def list_away_keys(self) -> list[str]:
        """The areas away from their home."""
        return [
            area_key
            for host_key, tree in self.trees.items()
            for area_key in list_area_keys(tree)
            if build_home_key(area_key) != host_key
        ]

    def list_window_keys(self) -> list[str]:
        """The windows of undocked areas."""
        return [host_key for host_key in self.trees if is_window_key(host_key)]

    def get_tree(self, host_key: str) -> DockNode | None:
        """The host's whole tree (a home's holds its own area, also while that area is away)."""
        if host_key in self.trees or is_window_key(host_key):
            return self.trees.get(host_key)
        return Leaf(host_key.removeprefix(_HOME_PREFIX))

    def get_shown_tree(self, host_key: str) -> DockNode | None:
        """What the host shows: its areas that are not elsewhere, nor replaced by a twin that is away."""
        tree = self.get_tree(host_key)
        if tree is None:
            return None
        return keep_areas(tree, {key for key in list_area_keys(tree) if self._is_shown_in(key, host_key)})

    def restricted_to(self, existing_keys: set[str]) -> "DockLayout":
        """The layout of only these areas (the others do not exist now, e.g. no episode is open): what was in the home
        of a missing area is at its own home meanwhile."""
        restricted = DockLayout(geometries=self.geometries)
        for host_key, tree in self.trees.items():
            if is_window_key(host_key) or host_key.removeprefix(_HOME_PREFIX) in existing_keys:
                existing_tree = keep_areas(tree, existing_keys)
                if existing_tree is not None:
                    restricted.trees[host_key] = existing_tree
        return restricted

    def can_place(self, area_key: str, target_key: str) -> bool:
        """False where an area would end inside itself, now or once every away area is back home."""
        if area_key == target_key:
            return False
        host_key = self.get_host_key(target_key)
        if is_window_key(host_key) or host_key == build_home_key(area_key):
            return True
        return area_key not in self._list_owners(_get_whole_key(host_key.removeprefix(_HOME_PREFIX)))

    # ----- Changing ----------------------------------------------------------------

    def open_window(self, area_key: str) -> str:
        """The area alone in a new window; its key."""
        self.send_home(area_key)
        used_keys = set(self.trees) | set(self.geometries)
        number = next(n for n in range(1, len(used_keys) + 2) if f"{_WINDOW_PREFIX}{n}" not in used_keys)
        window_key = f"{_WINDOW_PREFIX}{number}"
        self.trees[window_key] = Leaf(area_key)
        return window_key

    def place(self, area_key: str, target_key: str, side: DropSide) -> bool:
        """The area beside the target (or in a tab with it); False (nothing changed) where it cannot go."""
        if not self.can_place(area_key, target_key):
            return False
        host_key = self.get_host_key(target_key)
        self.send_home(area_key)
        if host_key != build_home_key(area_key):  # dropped on a guest of its own home: it only goes home
            self.trees[host_key] = _insert(self.get_tree(host_key), Leaf(area_key), target_key, side)
        return True

    def send_home(self, area_key: str) -> None:
        """The area back to its initial place; a window left empty disappears."""
        host_key = self.get_host_key(area_key)
        if host_key == build_home_key(area_key):
            return
        tree = self.trees[host_key]
        remaining_tree = keep_areas(tree, set(list_area_keys(tree)) - {area_key})
        if remaining_tree is None or remaining_tree == Leaf(host_key.removeprefix(_HOME_PREFIX)):
            self._forget_host(host_key)
        else:
            self.trees[host_key] = remaining_tree

    def send_copies_home(self, area_key: str) -> None:
        """The area and its twins back to their initial places."""
        for copy_key in list_copies(area_key):
            self.send_home(copy_key)

    def close_window(self, window_key: str) -> None:
        """Every area of the window back to its initial place."""
        for area_key in list_area_keys(self.trees[window_key]):
            self.send_home(area_key)

    def reset(self) -> None:
        """Every area back home, no window left."""
        self.trees.clear()
        self.geometries.clear()

    # ----- Saving ------------------------------------------------------------------

    def to_json(self) -> str:
        """The layout as JSON text, saved between sessions."""
        trees = {host_key: _node_to_dict(tree) for host_key, tree in self.trees.items()}
        return json.dumps({"trees": trees, "geometries": self.geometries})

    @classmethod
    def from_json(cls, layout_text: str, known_area_keys: set[str]) -> "DockLayout":
        """The saved layout without what the app no longer has; an unreadable one is an empty layout."""
        layout = cls()
        try:
            saved = json.loads(layout_text)
            saved_trees = {key: _node_from_dict(saved_tree) for key, saved_tree in saved["trees"].items()}
            geometries = {str(key): str(geometry) for key, geometry in saved["geometries"].items()}
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            return layout
        for host_key, tree in saved_trees.items():
            layout._restore_host(host_key, tree, known_area_keys)
        for twin_keys in TWIN_AREAS:  # only one copy is away
            for area_key in twin_keys:
                if layout.get_away_copy(area_key) != area_key:
                    layout.send_home(area_key)
        layout.geometries = {key: geometry for key, geometry in geometries.items() if key in layout.trees}
        return layout

    def _restore_host(self, host_key: str, tree: DockNode, known_area_keys: set[str]) -> None:
        """Add a saved host, unless it is unknown; without the areas unknown, placed twice, or inside themselves."""
        own_key = host_key.removeprefix(_HOME_PREFIX)
        if not is_window_key(host_key) and (own_key == host_key or own_key not in known_area_keys):
            return
        owners = set() if is_window_key(host_key) else self._list_owners(_get_whole_key(own_key))
        guest_keys = {
            key
            for key in list_area_keys(tree)
            if key in known_area_keys and not self.is_away(key) and key not in owners and key != own_key
        }
        tree_keys = list_area_keys(tree)
        is_own_kept = is_window_key(host_key) or tree_keys.count(own_key) == 1
        if not guest_keys or not is_own_kept or len(set(tree_keys)) != len(tree_keys):
            return
        self.trees[host_key] = keep_areas(tree, guest_keys | {own_key})

    def _is_shown_in(self, area_key: str, host_key: str) -> bool:
        return self.get_host_key(area_key) == host_key and self.get_away_copy(area_key) in (None, area_key)

    def _forget_host(self, host_key: str) -> None:
        self.trees.pop(host_key, None)
        self.geometries.pop(host_key, None)

    def _list_owners(self, area_key: str) -> set[str]:
        """The area and every area it is inside of, at home or where it is now (so no move can close a loop)."""
        owners: set[str] = set()
        waiting_keys = [area_key]
        while waiting_keys:
            owner_key = waiting_keys.pop()
            if not owner_key or owner_key in owners:
                continue
            owners.add(owner_key)
            waiting_keys.append(_get_whole_key(owner_key))
            host_key = self.get_host_key(owner_key)
            if not is_window_key(host_key):
                waiting_keys.append(_get_whole_key(host_key.removeprefix(_HOME_PREFIX)))
        return owners


def _get_whole_key(area_key: str) -> str:
    """The area this one is a part of ("" for none): "rushes.takes" for "rushes.takes.table"."""
    return area_key.rpartition(".")[0]


def _insert(node: DockNode, new_leaf: Leaf, target_key: str, side: DropSide) -> DockNode:
    """The tree with the new area beside the target, in the target's row, column or tabs when there is one."""
    if isinstance(node, Leaf):
        return _join(node, new_leaf, side) if node.area_key == target_key else node
    position = next((i for i, child in enumerate(node.children) if child == Leaf(target_key)), None)
    if isinstance(node, Tabs) and position is not None:
        if side is DropSide.TAB:
            children = (*node.children[: position + 1], new_leaf, *node.children[position + 1 :])
            return Tabs(children, position + 1)
        return _join(node, new_leaf, side)  # beside the tabs, not inside one of them
    if isinstance(node, Split) and position is not None and _is_along(node, side):
        insert_at = position if side in _SIDES_BEFORE else position + 1
        children = (*node.children[:insert_at], new_leaf, *node.children[insert_at:])
        return Split(node.is_horizontal, children, _halve_size(node, position))
    return replace(node, children=tuple(_insert(child, new_leaf, target_key, side) for child in node.children))


def _is_along(split: Split, side: DropSide) -> bool:
    return side is not DropSide.TAB and split.is_horizontal == (side in _HORIZONTAL_SIDES)


def _halve_size(split: Split, position: int) -> tuple[int, ...]:
    """The sizes once the node at this position shares its place with a new neighbor."""
    if len(split.sizes) != len(split.children):
        return ()
    half = max(1, split.sizes[position] // 2)
    return (*split.sizes[:position], half, half, *split.sizes[position + 1 :])


def _join(node: DockNode, new_leaf: Leaf, side: DropSide) -> DockNode:
    if side is DropSide.TAB:
        return Tabs((node, new_leaf), 1)
    children = (new_leaf, node) if side in _SIDES_BEFORE else (node, new_leaf)
    return Split(side in _HORIZONTAL_SIDES, children)


def _node_to_dict(node: DockNode) -> dict:
    if isinstance(node, Leaf):
        return {"area": node.area_key}
    children = [_node_to_dict(child) for child in node.children]
    if isinstance(node, Split):
        return {"split": "horizontal" if node.is_horizontal else "vertical", "children": children, "sizes": node.sizes}
    return {"tabs": children, "current": node.current_index}


def _node_from_dict(saved_node: dict) -> DockNode:
    if "area" in saved_node:
        return Leaf(str(saved_node["area"]))
    if "split" in saved_node:
        children = _children_from_list(saved_node["children"])
        sizes = tuple(int(size) for size in saved_node["sizes"])
        return Split(saved_node["split"] == "horizontal", children, sizes)
    return Tabs(_children_from_list(saved_node["tabs"]), int(saved_node["current"]))


def _children_from_list(saved_children: list[dict]) -> tuple[DockNode, ...]:
    children = tuple(_node_from_dict(saved_child) for saved_child in saved_children)
    if not children:
        raise ValueError("a split or tabs without areas")
    return children
