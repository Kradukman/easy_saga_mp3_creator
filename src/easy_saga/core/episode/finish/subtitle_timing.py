"""The subtitles as an SRT shows them: cut to be read, on at most two short lines, shown long enough.

Each row of the table becomes one or more subtitles:
- a text longer than `largest_lines` × `largest_line_characters` is cut into parts (at a sentence end when it can,
  else between words), each with the speaker's name again (a subtitle must be understood alone), the row's time
  shared by their lengths;
- a part is written on one line, or two lines cut between words as near the middle as they fit;
- it shows at least `smallest_display_seconds` and long enough to be read (`reading_characters_per_second`), at most
  `largest_display_seconds`, but is never stretched over the next one (a line heard that short stays that short);
  a sound found without a length shows `sound_display_seconds`, as long as the next subtitle leaves it.

Grouped quick lines (`is_grouped`): lines too quick to be read alone (the next one starts before the subtitle could be
read) are shown together, one per line with a dash ("- Joris: Hein ? Que…" / "- (Bruit de sable qui bouge)"), at
most `group_largest_lines` of them, within `group_largest_seconds` of the first; a long line (wrapped, cut) stays alone.
"""

import re
from collections.abc import Iterable, Sequence

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.sections import TimingRules
from easy_saga.core.episode.finish.final_subtitles import SubtitleRow
from easy_saga.core.episode.finish.finish_script_items import SubtitleKind

_SENTENCE_END_PATTERN = re.compile(r"[.?!…]+[\"'»”)\]]*$")
_SPEAKER_SEPARATOR = ": "
_GROUP_DASH = "- "  # before each line of grouped quick lines


def build_srt_segments(
    rows: Iterable[SubtitleRow], shown_kinds: frozenset[SubtitleKind], rules: TimingRules, is_grouped: bool = False
) -> tuple[SubtitleSegment, ...]:
    """The subtitles of the rows in the SRT (not cut, of a shown kind), in time order, timed and laid out; quick lines
    grouped when `is_grouped`."""
    kept_rows = sorted(
        (row for row in rows if row.is_exported and row.kind in shown_kinds),
        key=lambda row: (row.start_seconds, row.end_seconds),
    )
    parts: list[SubtitleSegment] = []
    for row in kept_rows:
        parts += _cut_row(row, rules)
    if is_grouped:
        parts = _group_quick_parts(parts, rules)
    return tuple(_time_parts(parts, rules))


def wrap_subtitle_text(text: str, rules: TimingRules) -> str:
    """The text on one line, or on two lines cut between words as near the middle as both fit."""
    if len(text) <= rules.largest_line_characters or rules.largest_lines < 2:
        return text
    space_positions = [position for position, character in enumerate(text) if character == " "]
    fitting = [
        position
        for position in space_positions
        if position <= rules.largest_line_characters and len(text) - position - 1 <= rules.largest_line_characters
    ]
    candidates = fitting or space_positions
    if not candidates:
        return text
    middle = len(text) / 2
    cut_position = min(candidates, key=lambda position: abs(position - middle))
    return f"{text[:cut_position]}\n{text[cut_position + 1 :]}"


def _cut_row(row: SubtitleRow, rules: TimingRules) -> list[SubtitleSegment]:
    """The row's subtitles: its text in parts that fit, each with the speaker, the row's time shared by length."""
    prefix = f"{row.speaker}{_SPEAKER_SEPARATOR}" if row.speaker else ""
    largest_characters = rules.largest_line_characters * rules.largest_lines
    text_parts = _cut_text(
        " ".join(row.text.split()), max(rules.largest_line_characters // 2, largest_characters - len(prefix))
    )
    end_seconds = max(row.end_seconds, row.start_seconds)  # a sound found without a length keeps none here
    total_length = sum(len(text_part) for text_part in text_parts) or 1
    segments = []
    part_start = row.start_seconds
    for text_part in text_parts:
        part_end = part_start + (end_seconds - row.start_seconds) * len(text_part) / total_length
        segments.append(SubtitleSegment(part_start, part_end, wrap_subtitle_text(prefix + text_part, rules)))
        part_start = part_end
    return segments


def _cut_text(text: str, largest_characters: int) -> list[str]:
    """Parts of at most `largest_characters` (a longer word alone), cut after a sentence end when the part is at
    least half full, else at the last word that fits."""
    parts: list[str] = []
    words: list[str] = []
    for word in text.split(" "):
        candidate = " ".join([*words, word])
        if words and len(candidate) > largest_characters:
            cut_index = _find_sentence_cut(words, largest_characters)
            parts.append(" ".join(words[:cut_index]))
            words = words[cut_index:]
        words.append(word)
    if words:
        parts.append(" ".join(words))
    return [part for part in parts if part]


def _find_sentence_cut(words: list[str], largest_characters: int) -> int:
    """After the last word ending a sentence, if the part then holds at least half; else after every word."""
    for cut_index in range(len(words), 0, -1):
        if (
            _SENTENCE_END_PATTERN.search(words[cut_index - 1])
            and len(" ".join(words[:cut_index])) >= largest_characters / 2
        ):
            return cut_index
    return len(words)


def _group_quick_parts(parts: Sequence[SubtitleSegment], rules: TimingRules) -> list[SubtitleSegment]:
    """The parts with each run of quick one-line parts shown as one subtitle, a line each with a dash."""
    grouped: list[SubtitleSegment] = []
    part_index = 0
    while part_index < len(parts):
        group = [parts[part_index]]
        part_index += 1
        while part_index < len(parts) and _joins_group(group, parts[part_index], rules):
            group.append(parts[part_index])
            part_index += 1
        grouped.append(_merge_group(group) if len(group) > 1 else group[0])
    return grouped


def _joins_group(group: list[SubtitleSegment], next_part: SubtitleSegment, rules: TimingRules) -> bool:
    """The next part comes before the group could be read, near its start, and every line fits on one line."""
    waiting_seconds = next_part.start_seconds - group[0].start_seconds
    if len(group) >= rules.group_largest_lines or waiting_seconds > rules.group_largest_seconds:
        return False
    if not all(_fits_one_line(part, rules) for part in (*group, next_part)):
        return False
    return waiting_seconds < _measure_reading_seconds([part.text for part in group], rules)


def _fits_one_line(part: SubtitleSegment, rules: TimingRules) -> bool:
    return "\n" not in part.text and len(_GROUP_DASH) + len(part.text) <= rules.largest_line_characters


def _merge_group(group: list[SubtitleSegment]) -> SubtitleSegment:
    text = "\n".join(f"{_GROUP_DASH}{part.text}" for part in group)
    return SubtitleSegment(group[0].start_seconds, max(part.end_seconds for part in group), text)


def _measure_reading_seconds(texts: Sequence[str], rules: TimingRules) -> float:
    """How long these texts must show to be read: at least `smallest_display_seconds`."""
    character_count = sum(len(text.replace("\n", " ")) for text in texts)
    return max(rules.smallest_display_seconds, character_count / rules.reading_characters_per_second)


def _time_parts(parts: Sequence[SubtitleSegment], rules: TimingRules) -> list[SubtitleSegment]:
    """Each part long enough to be read, not too long, never stretched over the next one."""
    timed = []
    for part_index, part in enumerate(parts):
        shortest_seconds = _measure_reading_seconds([part.text], rules)
        if part.end_seconds <= part.start_seconds:  # a sound found without its length
            shortest_seconds = max(shortest_seconds, rules.sound_display_seconds)
        end_seconds = min(
            max(part.end_seconds, part.start_seconds + shortest_seconds),
            part.start_seconds + rules.largest_display_seconds,
        )
        if part_index + 1 < len(parts):  # never over the next one: stretched only up to it
            next_start = parts[part_index + 1].start_seconds - rules.smallest_gap_seconds
            end_seconds = min(end_seconds, max(next_start, part.end_seconds))
        timed.append(SubtitleSegment(part.start_seconds, max(end_seconds, part.start_seconds), part.text))
    return timed
