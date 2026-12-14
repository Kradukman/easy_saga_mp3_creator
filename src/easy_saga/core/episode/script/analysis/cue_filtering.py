"""Which of the lines parsed as character cues really are cues, from the whole script.

A line alone can look like a name: a bold heading ("Nouveau générique"), or a short speech said right after its
speaker's name ("Vieille dame" then "A TAAAABLE"). The main characters' cues tell them apart:
- the cues of a script share one formatting (all bold, or none): a name line of the other kind is not a cue;
- a speaker's name is followed by what they say: a "name" right after a name with no dialog yet is that speech,
  unless it is a main character's name.
Inline cues ("Joe: dialog") hold their dialog on their line: these rules leave them as they are.
"""

from collections import Counter

from easy_saga.core.episode.script.analysis.character_cue_parsing import CharacterCue
from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.script_line import ScriptLine

# A name with at least this many cues is a main character's; a casting list or a title names each once.
MIN_CUES_PER_REAL_CHARACTER = 3
# The main characters' cues set the cues' formatting when at least this share of them agree.
_SMALLEST_SHARE_OF_ONE_FORMATTING = 0.9


def find_main_names(cues_by_line_index: dict[int, CharacterCue]) -> set[str]:
    """The name keys of the characters with at least `MIN_CUES_PER_REAL_CHARACTER` cues."""
    return keep_repeated_names(Counter(name_key(cue.name) for cue in cues_by_line_index.values()))


def keep_repeated_names(name_counts: Counter) -> set[str]:
    """The names counted at least `MIN_CUES_PER_REAL_CHARACTER` times: those of real characters."""
    return {name for name, count in name_counts.items() if count >= MIN_CUES_PER_REAL_CHARACTER}


def keep_real_cues(
    lines: tuple[ScriptLine, ...], cues_by_line_index: dict[int, CharacterCue]
) -> dict[int, CharacterCue]:
    """The cues left once the lines formatted unlike the cues and the speeches taken for cues are removed."""
    formatted_alike = _keep_cues_formatted_alike(lines, cues_by_line_index)
    return _drop_speeches_taken_for_cues(lines, formatted_alike)


def _keep_cues_formatted_alike(
    lines: tuple[ScriptLine, ...], cues_by_line_index: dict[int, CharacterCue]
) -> dict[int, CharacterCue]:
    """Remove the name-only cues whose boldness differs from the main characters' cues (when those agree)."""
    main_names = find_main_names(cues_by_line_index)
    main_boldness = Counter(
        lines[line_index].is_bold
        for line_index, cue in cues_by_line_index.items()
        if name_key(cue.name) in main_names and cue.dialog_start is None
    )
    if not main_boldness:
        return cues_by_line_index
    cues_boldness, count = main_boldness.most_common(1)[0]
    if count < _SMALLEST_SHARE_OF_ONE_FORMATTING * main_boldness.total():
        return cues_by_line_index
    return {
        line_index: cue
        for line_index, cue in cues_by_line_index.items()
        if cue.dialog_start is not None or lines[line_index].is_bold == cues_boldness
    }


def _drop_speeches_taken_for_cues(
    lines: tuple[ScriptLine, ...], cues_by_line_index: dict[int, CharacterCue]
) -> dict[int, CharacterCue]:
    """Remove a name-only cue said right after a name-only cue, unless it names a main character."""
    main_names = find_main_names(cues_by_line_index)
    kept_cues = {}
    for line_index in sorted(cues_by_line_index):
        cue = cues_by_line_index[line_index]
        previous_cue = kept_cues.get(_find_previous_text_line(lines, line_index))
        is_said_after_a_name = (
            cue.dialog_start is None and previous_cue is not None and previous_cue.dialog_start is None
        )
        if is_said_after_a_name and name_key(cue.name) not in main_names:
            continue
        kept_cues[line_index] = cue
    return kept_cues


def _find_previous_text_line(lines: tuple[ScriptLine, ...], line_index: int) -> int:
    """The index of the nearest non-blank line above, or -1."""
    previous_index = line_index - 1
    while previous_index >= 0 and lines[previous_index].is_blank:
        previous_index -= 1
    return previous_index
