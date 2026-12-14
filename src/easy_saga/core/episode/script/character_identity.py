"""Who really speaks: the user's decisions about character names, applied on top of the analysis.

Three kinds of decisions, all reversible:
- merges: "Coquelicot" is a typo of "Coquelicod" -> one character;
- splits: "Joe + Lala" is a line said by Joe and by Lala -> each gets the line;
- group lines: a "Tous" line is said, in this scene, by the characters chosen by the user.

The suggestions (similar names, shared names, group lines) are computed in `character_suggestions.py`, so the UI
only displays them and sends back the user's answers. With several episodes, they also use what the other episodes
know (`ProjectNameKnowledge`): their names and line counts, their merges, and the pairs said to be different.
"""

from dataclasses import dataclass, replace

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_anchor import is_line_unchanged, match_unchanged_lines
from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.script_line import ScriptLine

# Names meaning "several characters at once", compared without case and accents.
_BUILT_IN_GROUP_NAME_KEYS = {
    "tous",
    "toutes",
    "tout le monde",
    "tout le groupe",
    "le groupe",
    "ensemble",
    "choeur",
    "chœur",
    "les deux",
    "everyone",
    "everybody",
    "all",
    "all together",
    "group",
    "chorus",
    "both",
}
_MAX_MERGE_CHAIN_LENGTH = 10


@dataclass(frozen=True)
class CharacterDecisions:
    """All the user's decisions about characters (immutable: each change makes a new object).

    Attributes:
        merged_names: (variant, kept name) pairs: the variant is the same character.
        split_names: (shared name, parts): lines of the shared name are said by each part.
        dismissed_similar_pairs: (name, name) pairs, sorted, confirmed as different characters.
        dismissed_shared_names: Names confirmed as one character despite a separator.
        group_names: Extra collective names added by the user ("Les gardes").
        line_speakers: (cue line index, cue line text, speakers) chosen for group lines.
    """

    merged_names: tuple[tuple[str, str], ...] = ()
    split_names: tuple[tuple[str, tuple[str, ...]], ...] = ()
    dismissed_similar_pairs: tuple[tuple[str, str], ...] = ()
    dismissed_shared_names: tuple[str, ...] = ()
    group_names: tuple[str, ...] = ()
    line_speakers: tuple[tuple[int, str, tuple[str, ...]], ...] = ()

    def with_merge(self, variant_name: str, kept_name: str) -> "CharacterDecisions":
        """Merge `variant_name` into `kept_name` (names already merged into the variant follow)."""
        updated_merges = tuple(
            (merged_variant, kept_name if merged_kept == variant_name else merged_kept)
            for merged_variant, merged_kept in self.merged_names
            if merged_variant != variant_name
        )
        return replace(self, merged_names=updated_merges + ((variant_name, kept_name),))

    def without_merges_into(self, kept_name: str) -> "CharacterDecisions":
        """Separate again all the names merged into `kept_name`."""
        return replace(self, merged_names=tuple(merge for merge in self.merged_names if merge[1] != kept_name))

    def with_split(self, shared_name: str, part_names: tuple[str, ...]) -> "CharacterDecisions":
        """Give the lines of `shared_name` to each of `part_names`."""
        return replace(self, split_names=self.without_split(shared_name).split_names + ((shared_name, part_names),))

    def without_split(self, shared_name: str) -> "CharacterDecisions":
        """The decisions without the split of the characters sharing `shared_name`."""
        return replace(self, split_names=tuple(split for split in self.split_names if split[0] != shared_name))

    def with_dismissed_pair(self, first_name: str, second_name: str) -> "CharacterDecisions":
        """Remember that these two similar names are different characters."""
        return replace(
            self, dismissed_similar_pairs=self.dismissed_similar_pairs + (sorted_name_pair(first_name, second_name),)
        )

    def with_dismissed_shared_name(self, shared_name: str) -> "CharacterDecisions":
        """Remember that this name is one character, even with a separator in it."""
        return replace(self, dismissed_shared_names=self.dismissed_shared_names + (shared_name,))

    def with_group_name(self, group_name: str) -> "CharacterDecisions":
        """Treat this name as a collective name (its lines get chosen speakers)."""
        return replace(self, group_names=self.group_names + (group_name,))

    def with_line_speakers(self, line_choices: list[tuple[int, str, tuple[str, ...]]]) -> "CharacterDecisions":
        """Set the speakers of these group lines (replacing previous choices for them)."""
        chosen_line_indexes = {line_index for line_index, _line_text, _speakers in line_choices}
        kept_choices = tuple(choice for choice in self.line_speakers if choice[0] not in chosen_line_indexes)
        return replace(self, line_speakers=kept_choices + tuple(line_choices))

    def without_line_speakers(self, line_indexes: set[int]) -> "CharacterDecisions":
        """Forget the speakers chosen for these group lines."""
        return replace(
            self, line_speakers=tuple(choice for choice in self.line_speakers if choice[0] not in line_indexes)
        )


def list_merged_variants(decisions: CharacterDecisions, kept_name: str) -> tuple[str, ...]:
    """The names merged into `kept_name` by the user, also through a chain (Joey -> Jo -> Joe)."""
    kept_names_by_variant = dict(decisions.merged_names)
    return tuple(
        variant_name
        for variant_name in kept_names_by_variant
        if variant_name != kept_name and _follow_merges(variant_name, kept_names_by_variant) == kept_name
    )


def without_unused_merges(decisions: CharacterDecisions, written_names: tuple[str, ...]) -> CharacterDecisions:
    """Forget the merges of names no cue uses anymore: such a name, typed again later, is a new character.

    Args:
        written_names: The script's character names as written (before the user's decisions).

    A merge is kept while its name is written, or reached through a kept merge (Joey -> Jo -> Joe keeps
    Jo -> Joe while "Joey" is written); the parts of a split and the chosen group speakers count as written.
    """
    used_keys = {name_key(name) for name in written_names}
    used_keys |= {name_key(part) for _shared_name, parts in decisions.split_names for part in parts}
    used_keys |= {name_key(speaker) for _index, _text, speakers in decisions.line_speakers for speaker in speakers}
    kept_merges: list[tuple[str, str]] = []
    has_new_merge = True
    while has_new_merge:  # a kept merge makes its kept name used: chains are followed
        new_merges = [
            merge for merge in decisions.merged_names if merge not in kept_merges and name_key(merge[0]) in used_keys
        ]
        kept_merges += new_merges
        used_keys |= {name_key(kept_name) for _variant, kept_name in new_merges}
        has_new_merge = bool(new_merges)
    return replace(decisions, merged_names=tuple(merge for merge in decisions.merged_names if merge in kept_merges))


def is_group_name(name: str, decisions: CharacterDecisions) -> bool:
    """True for "Tous", "Tout le monde", "Everyone"… and the names the user marked as groups."""
    character_key = name_key(name)
    return character_key in _BUILT_IN_GROUP_NAME_KEYS or character_key in {
        name_key(group) for group in decisions.group_names
    }


def resolve_speaker_names(cue_line_index: int, speaker_name: str, decisions: CharacterDecisions) -> tuple[str, ...]:
    """Characters really speaking a line: chosen group speakers, else split parts, each merged."""
    line_choices = {line_index: speakers for line_index, _line_text, speakers in decisions.line_speakers}
    split_parts = dict(decisions.split_names)
    if cue_line_index in line_choices:
        speaker_names = line_choices[cue_line_index]
    else:
        speaker_names = split_parts.get(speaker_name, (speaker_name,))
    kept_names_by_variant = dict(decisions.merged_names)
    resolved_names = [_follow_merges(name, kept_names_by_variant) for name in speaker_names]
    return tuple(dict.fromkeys(resolved_names))  # unique, in order


def apply_character_decisions(analyzed_script: AnalyzedScript, decisions: CharacterDecisions) -> AnalyzedScript:
    """Return a copy of the analysis where each line lists the characters really speaking it."""
    valid_decisions = _without_stale_line_speakers(decisions, analyzed_script.loaded_script.lines)
    resolved_lines = []
    cue_line_index = -1
    for classified_line in analyzed_script.classified_lines:
        if classified_line.is_cue_line:
            cue_line_index = classified_line.line_index
        if not classified_line.speaker_name:
            resolved_lines.append(classified_line)
            continue
        # Dialog lines below a cue (block style) follow the choices made on the cue line.
        speaker_names = resolve_speaker_names(cue_line_index, classified_line.speaker_name, valid_decisions)
        resolved_lines.append(replace(classified_line, speaker_names=speaker_names))
    character_names = {
        speaker_name
        for classified_line in resolved_lines
        if classified_line.is_cue_line
        for speaker_name in classified_line.speaker_names
    }
    return replace(
        analyzed_script,
        classified_lines=tuple(resolved_lines),
        character_names=tuple(sorted(character_names, key=str.casefold)),
    )


def character_decisions_to_json(decisions: CharacterDecisions) -> dict:
    """Convert the decisions to a JSON-ready dictionary."""
    return {
        "merged_names": [list(merge) for merge in decisions.merged_names],
        "split_names": [[shared_name, list(parts)] for shared_name, parts in decisions.split_names],
        "dismissed_similar_pairs": [list(pair) for pair in decisions.dismissed_similar_pairs],
        "dismissed_shared_names": list(decisions.dismissed_shared_names),
        "group_names": list(decisions.group_names),
        "line_speakers": [
            [line_index, line_text, list(speakers)] for line_index, line_text, speakers in decisions.line_speakers
        ],
    }


def character_decisions_from_json(json_decisions: dict, lines: tuple[ScriptLine, ...]) -> CharacterDecisions:
    """Rebuild saved decisions; malformed parts are ignored, stale group line choices dropped."""
    if not isinstance(json_decisions, dict):
        return CharacterDecisions()
    try:
        decisions = CharacterDecisions(
            merged_names=tuple((str(variant), str(kept)) for variant, kept in json_decisions.get("merged_names", [])),
            split_names=tuple(
                (str(shared_name), tuple(str(part) for part in parts))
                for shared_name, parts in json_decisions.get("split_names", [])
            ),
            dismissed_similar_pairs=tuple(
                sorted_name_pair(str(first), str(second))
                for first, second in json_decisions.get("dismissed_similar_pairs", [])
            ),
            dismissed_shared_names=tuple(str(name) for name in json_decisions.get("dismissed_shared_names", [])),
            group_names=tuple(str(name) for name in json_decisions.get("group_names", [])),
            line_speakers=tuple(
                (int(line_index), str(line_text), tuple(str(speaker) for speaker in speakers))
                for line_index, line_text, speakers in json_decisions.get("line_speakers", [])
            ),
        )
    except (TypeError, ValueError):
        return CharacterDecisions()
    return _without_stale_line_speakers(decisions, lines)


def _follow_merges(name: str, kept_names_by_variant: dict[str, str]) -> str:
    """Kept name of a merged variant (merges can chain; cycles are cut)."""
    for _step in range(_MAX_MERGE_CHAIN_LENGTH):
        if name not in kept_names_by_variant:
            break
        name = kept_names_by_variant[name]
    return name


def sorted_name_pair(first_name: str, second_name: str) -> tuple[str, str]:
    """The two names in alphabetical order: a pair saved the same whatever the order given."""
    return tuple(sorted((first_name, second_name)))


def _without_stale_line_speakers(decisions: CharacterDecisions, lines: tuple[ScriptLine, ...]) -> CharacterDecisions:
    """Drop group line choices whose line text changed since (the script file was edited)."""
    valid_choices = tuple(choice for choice in decisions.line_speakers if is_line_unchanged(lines, *choice[:2]))
    return replace(decisions, line_speakers=valid_choices)


def reanchor_line_speakers(
    decisions: CharacterDecisions, old_lines: tuple[ScriptLine, ...], new_lines: tuple[ScriptLine, ...]
) -> CharacterDecisions:
    """Follow the lines after an edit of the text: a line inserted above moves the group lines' choices below it
    (a choice on a changed or removed line is dropped)."""
    new_index_by_old_index = match_unchanged_lines(old_lines, new_lines)
    followed_choices = tuple(
        (new_index_by_old_index[line_index], line_text, speakers)
        for line_index, line_text, speakers in decisions.line_speakers
        if line_index in new_index_by_old_index
    )
    return replace(decisions, line_speakers=followed_choices)
