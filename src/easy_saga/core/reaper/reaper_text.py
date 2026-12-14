"""Text written for Reaper's files (a project .rpp, a media explorer file list), quoted one way, and read back; and
the nested chunks of a project (`<TRACK` … `>`): where one ends, how a line is indented."""

from collections.abc import Sequence

_QUOTES = ('"', "'", "`")


def quote_for_reaper(text: str) -> str:
    """A string as Reaper reads it: in double quotes, or single quotes or backticks when it holds double quotes.
    Reaper has no escape character, so a text holding all three loses its backticks (turned into single quotes)."""
    for quote in _QUOTES:
        if quote not in text:
            return f"{quote}{text}{quote}"
    return "`" + text.replace("`", "'") + "`"


def quote_when_needed(text: str) -> str:
    """A word as Reaper writes it when it may: bare when it has no space nor quote (`PRESETNAME my_preset`,
    `<JS loser/4BandEQ ""`), else quoted (`quote_for_reaper`)."""
    if text and not any(character.isspace() or character in _QUOTES for character in text):
        return text
    return quote_for_reaper(text)


def split_reaper_line(line: str) -> list[str]:
    """The words of a line of a Reaper file, unquoted: `NAME "Joe 1"` gives ["NAME", "Joe 1"]. A word in double
    quotes, single quotes or backticks runs to the same quote (as `quote_for_reaper` writes); others end at a
    space."""
    words = []
    text = line.strip()
    position = 0
    while position < len(text):
        if text[position].isspace():
            position += 1
            continue
        quote = text[position]
        if quote in _QUOTES:
            closing = text.find(quote, position + 1)
            end = closing if closing != -1 else len(text)
            words.append(text[position + 1 : end])
            position = end + 1
            continue
        end = position
        while end < len(text) and not text[end].isspace():
            end += 1
        words.append(text[position:end])
        position = end
    return words


def find_chunk_end(lines: Sequence[str], start_index: int, must_close: bool = False) -> int:
    """The index of the `>` closing the chunk opened at `start_index` (lines indented or stripped); the last line when
    the chunk is not closed.

    Raises:
        ValueError: the chunk is not closed and `must_close` (a whole project read: it is not a Reaper project).
    """
    depth = 0
    for line_index in range(start_index, len(lines)):
        depth += count_depth_change(lines[line_index].strip())
        if depth == 0:
            return line_index
    if must_close:
        raise ValueError("not a Reaper project")
    return len(lines) - 1


def count_depth_change(stripped_line: str) -> int:
    """+1 for a line opening a chunk (`<TRACK`…), -1 for the `>` closing one, 0 for a setting."""
    if stripped_line.startswith("<"):
        return 1
    return -1 if stripped_line == ">" else 0


def list_own_line_indexes(chunk_lines: Sequence[str]) -> list[int]:
    """The indexes of a chunk's own settings: the lines directly inside it (its first line opens it, its last closes
    it), not those of its sub-chunks."""
    own_line_indexes = []
    depth = 0
    for line_index in range(1, len(chunk_lines) - 1):
        stripped = chunk_lines[line_index].strip()
        if depth == 0 and not stripped.startswith("<") and stripped != ">":
            own_line_indexes.append(line_index)
        depth += count_depth_change(stripped)
    return own_line_indexes


def list_sub_chunks(chunk_lines: Sequence[str]) -> list[list[str]]:
    """The stripped lines of each chunk directly inside a chunk (a track's effects, envelopes…)."""
    sub_chunks: list[list[str]] = []
    depth = 0
    for line in chunk_lines[1:-1]:
        stripped = line.strip()
        if depth > 0 or stripped.startswith("<"):
            if depth == 0:
                sub_chunks.append([])
            sub_chunks[-1].append(stripped)
        depth += count_depth_change(stripped)
    return sub_chunks


def indent_of(line: str) -> str:
    """The spaces before a line's setting."""
    return line[: len(line) - len(line.lstrip())]
