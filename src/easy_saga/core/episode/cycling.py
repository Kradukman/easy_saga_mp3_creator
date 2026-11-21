"""Go through places one after the other, back to the first after the last (a name clicked again and again)."""

from collections.abc import Sequence


def find_next_wrapping(positions: Sequence[int], after: int) -> int | None:
    """The first of `positions` (in order) after `after`, else the first one (wrap); None when there are none."""
    for position in positions:
        if position > after:
            return position
    return positions[0] if positions else None
