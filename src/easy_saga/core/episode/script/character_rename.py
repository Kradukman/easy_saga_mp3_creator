"""Rename a character inside a script's text and the user's character decisions.

A character's name comes from the cue lines of the script ("TYFUS", "Tyfus + Thuna"), and the user's
decisions about characters are keyed by names or cue texts. Renaming rewrites both, keeping the case
style of the script (a name written in capitals stays in capitals).
"""

from dataclasses import replace

from easy_saga.core.episode.script.name_matching import build_whole_word_pattern
from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.line_types import is_cue_type


def rename_in_text(text: str, old_name: str, new_name: str) -> str:
    """Replace `old_name` as a whole word, ignoring case; each replacement keeps the case style it replaces.

    "TYFUS + Thuna" with Tyfus -> Tyfius gives "TYFIUS + Thuna"; "AL" is not renamed inside "ALINE".
    """
    if not old_name.strip():
        return text
    return build_whole_word_pattern((old_name,)).sub(
        lambda name_match: match_case_style(new_name, name_match.group(0)), text
    )


def rename_names_in_text(text: str, old_names: tuple[str, ...], new_name: str) -> str:
    """`rename_in_text` for several names of the same character, in one pass (a new name is never renamed again).

    The longest names are tried first, so "Joe Black" is renamed as a whole, not its "Joe".
    """
    if not any(name.strip() for name in old_names):
        return text
    return build_whole_word_pattern(old_names).sub(
        lambda name_match: match_case_style(new_name, name_match.group(0)), text
    )


def contains_name(text: str, name: str) -> bool:
    """True when `name` is in `text` as a whole word, ignoring case."""
    return bool(name.strip()) and build_whole_word_pattern((name,)).search(text) is not None


def match_case_style(new_name: str, replaced_text: str) -> str:
    """The new name in the case style of the text it replaces: capitals stay capitals, else as typed."""
    has_letters = any(character.isalpha() for character in replaced_text)
    return new_name.upper() if has_letters and replaced_text.isupper() else new_name


def rename_in_character_decisions(decisions: CharacterDecisions, old_name: str, new_name: str) -> CharacterDecisions:
    """The same decisions after the rename: names and cue texts they hold are renamed too, so they stay valid."""

    def rename(text: str) -> str:
        return rename_in_text(text, old_name, new_name)

    return replace(
        decisions,
        merged_names=tuple((rename(variant), rename(kept)) for variant, kept in decisions.merged_names),
        split_names=tuple(
            (rename(shared_name), tuple(rename(part) for part in parts)) for shared_name, parts in decisions.split_names
        ),
        dismissed_similar_pairs=tuple(
            tuple(sorted((rename(first_name), rename(second_name))))
            for first_name, second_name in decisions.dismissed_similar_pairs
        ),
        dismissed_shared_names=tuple(rename(shared_name) for shared_name in decisions.dismissed_shared_names),
        group_names=tuple(rename(group_name) for group_name in decisions.group_names),
        line_speakers=tuple(
            (line_index, rename(line_text), tuple(rename(speaker) for speaker in speakers))
            for line_index, line_text, speakers in decisions.line_speakers
        ),
    )


def rename_in_script(
    script_elements: list[ScriptElement], decisions: CharacterDecisions, old_names: tuple[str, ...], new_name: str
) -> tuple[dict[int, str], CharacterDecisions]:
    """Rename a character in a script: the new text of each cue naming one of `old_names`, and the decisions after.

    `old_names[0]` is the character's name (the decisions follow it); the others are the same character's other names.
    """
    new_text_by_element_index = {
        element_index: rename_names_in_text(script_element.text, old_names, new_name)
        for element_index, script_element in enumerate(script_elements)
        if is_cue_type(script_element.element_type)
        and any(contains_name(script_element.text, name) for name in old_names)
    }
    return new_text_by_element_index, rename_in_character_decisions(decisions, old_names[0], new_name)
