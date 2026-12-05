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


def find_chunk_end(lines: Sequence[str], start_index: int) -> int:
    """The index of the `>` closing the chunk opened at `start_index` (lines indented or stripped); the last line when
    the chunk is not closed."""
    depth = 0
    for line_index in range(start_index, len(lines)):
        stripped = lines[line_index].strip()
        if stripped.startswith("<"):
            depth += 1
        elif stripped == ">":
            depth -= 1
            if depth == 0:
                return line_index
    return len(lines) - 1


def indent_of(line: str) -> str:
    """The spaces before a line's setting."""
    return line[: len(line) - len(line.lstrip())]
