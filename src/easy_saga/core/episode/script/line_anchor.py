"""What the user decided about a script line is saved with the line's index and text: the one place that finds the
line again after the script changed.

- `is_line_unchanged`: the saved line still has the saved text (else the decision is stale);
- `find_anchored_index`: the same index with the same text, else the nearest line with that text (lines were added
  or removed above), else None (the line is gone) — clip links, sound recommendations;
- `match_unchanged_lines`: after an edit of the text, where each unchanged line went (a line inserted above moves the
  ones below) — structure decisions, group lines' speakers.
"""

from collections.abc import Mapping
from difflib import SequenceMatcher

from easy_saga.core.episode.script.script_line import ScriptLine


def is_line_unchanged(lines: tuple[ScriptLine, ...], line_index: int, line_text: str) -> bool:
    """True when the line is still at `line_index` with the same text."""
    return 0 <= line_index < len(lines) and lines[line_index].text == line_text


def find_anchored_index(line_index: int, line_text: str, texts_by_index: Mapping[int, str]) -> int | None:
    """The saved line now: its index if its text is still there, else the nearest index with the same text."""
    if texts_by_index.get(line_index) == line_text:
        return line_index
    same_text_indexes = [index for index, text in texts_by_index.items() if text == line_text]
    if not same_text_indexes:
        return None
    return min(same_text_indexes, key=lambda index: abs(index - line_index))


def match_unchanged_lines(old_lines: tuple[ScriptLine, ...], new_lines: tuple[ScriptLine, ...]) -> dict[int, int]:
    """Old line index -> new line index, for the lines whose text did not change."""
    line_matcher = SequenceMatcher(
        None,
        [script_line.text for script_line in old_lines],
        [script_line.text for script_line in new_lines],
        autojunk=False,
    )
    new_index_by_old_index = {}
    for old_start, new_start, block_size in line_matcher.get_matching_blocks():
        for block_offset in range(block_size):
            new_index_by_old_index[old_start + block_offset] = new_start + block_offset
    return new_index_by_old_index
