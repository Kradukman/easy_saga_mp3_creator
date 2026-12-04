"""Reaper's folders in a project file: tracks are a flat list, and each track's `ISBUS` says how the folder depth
changes after it (`ISBUS 1 1` opens a folder, `ISBUS 2 -n` is the last track of n folders, `ISBUS 0 0` changes
nothing)."""

from collections.abc import Callable, Sequence
from typing import TypeVar

_Node = TypeVar("_Node")


def flatten_tree(nodes: Sequence[_Node], list_children: Callable[[_Node], Sequence[_Node]]) -> list[tuple[_Node, int]]:
    """The nodes in Reaper's flat order, each with the folder depth change after it (`write_isbus`): a node with
    children opens a folder (+1) and its last descendant closes it (-1 more); a node without children is a plain
    track, so a folder left empty is written as a track (a folder must have a last track to close it)."""
    flat_nodes: list[tuple[_Node, int]] = []
    for node in nodes:
        children = flatten_tree(list_children(node), list_children)
        if not children:
            flat_nodes.append((node, 0))
            continue
        last_child, last_depth_change = children[-1]
        children[-1] = (last_child, last_depth_change - 1)
        flat_nodes.append((node, 1))
        flat_nodes.extend(children)
    return flat_nodes


def write_isbus(depth_change: int) -> str:
    """The ISBUS line of a track whose folder depth changes by this much after it."""
    if depth_change > 0:
        return "ISBUS 1 1"
    if depth_change < 0:
        return f"ISBUS 2 {depth_change}"
    return "ISBUS 0 0"
