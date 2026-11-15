"""Who really speaks: the user's decisions about character names, applied on top of the analysis.

Three kinds of decisions, all reversible:
- merges: "Coquelicot" is a typo of "Coquelicod" -> one character;
- splits: "Joe + Lala" is a line said by Joe and by Lala -> each gets the line;
- group lines: a "Tous" line is said, in this scene, by the characters chosen by the user.

Suggestions are computed here too (similar names, shared names, group lines), so the
UI only displays them and sends back the user's answers. With several episodes, the
suggestions also use what the other episodes know (`ProjectNameKnowledge`): their names
and line counts, their merges, and the pairs the user said are different characters.
"""

import re
import unicodedata
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from enum import Enum

from easy_saga.core.episode.script.classified_script import AnalyzedScript, ClassifiedLine
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import ScriptLine
from easy_saga.core.episode.script.script_overview import CharacterStats, find_scene_at, list_scenes

# Names meaning "several characters at once", compared without case and accents.
_BUILT_IN_GROUP_NAME_KEYS = {
    "tous", "toutes", "tout le monde", "tout le groupe", "le groupe", "ensemble", "choeur", "chœur",
    "les deux", "everyone", "everybody", "all", "all together", "group", "chorus", "both",
}
# "Joe + Lala", "Joe & Lala", "Joe / Lala", "Joe, Lala", "Joe et Lala", "Joe and Lala".
_SHARED_NAME_SEPARATOR_PATTERN = re.compile(r"\s*(?:\+|&|/|,)\s*|\s+(?:et|and)\s+", re.IGNORECASE)
_DIGITS_PATTERN = re.compile(r"\d+")
# Similarity above which two names are proposed as a possible typo.
_MIN_SIMILARITY_RATIO = 0.8
# A name starting another one ("Destro" / "Destrokhorne") is proposed from this length.
_MIN_PREFIX_LENGTH = 4
# A variant spoken once or twice is probably a typo; more often, maybe another character (Dupont / Dupond).
_MAX_LINES_OF_PROBABLE_TYPO = 2
# Lines that separate two speaking turns: after them, the same character may simply go on speaking.
_TURN_SEPARATING_TYPES = {
    ScriptElementType.INDICATION,
    ScriptElementType.SOUND_DESIGN,
    ScriptElementType.MUSIC,
    ScriptElementType.SCENE,
}
# Without scenes, characters speaking within this many lines around a group line are suggested.
_GROUP_LINE_NEIGHBORHOOD = 30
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
        return replace(self, split_names=tuple(split for split in self.split_names if split[0] != shared_name))

    def with_dismissed_pair(self, first_name: str, second_name: str) -> "CharacterDecisions":
        """Remember that these two similar names are different characters."""
        return replace(self, dismissed_similar_pairs=self.dismissed_similar_pairs + (_sorted_pair(first_name, second_name),))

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
        return replace(self, line_speakers=tuple(choice for choice in self.line_speakers if choice[0] not in line_indexes))


class NameSimilarityVerdict(Enum):
    """What two similar names probably are, from how they speak in the script."""

    TYPO = "typo"  # the rare name never replies to the other and speaks once or twice
    UNSURE = "unsure"  # never reply to each other, but both speak often
    TWO_CHARACTERS = "two_characters"  # they reply to each other: a character doesn't answer themselves
    KNOWN_ELSEWHERE = "known_elsewhere"  # already the same character in another episode or in the project


# Order of the pairs shown to the user: what is already known first, then the likely typos.
_VERDICT_DISPLAY_ORDER = (
    NameSimilarityVerdict.KNOWN_ELSEWHERE,
    NameSimilarityVerdict.TYPO,
    NameSimilarityVerdict.UNSURE,
    NameSimilarityVerdict.TWO_CHARACTERS,
)


@dataclass(frozen=True)
class SimilarNamePair:
    """Two names that may be the same character with a typo.

    Attributes:
        first_name: The name spoken most often.
        second_name: The rarer name (the possible typo).
        verdict: What the pair probably is.
        direct_reply_count: How many times one speaks directly after the other (no direction in between).
        known_from_episode: The other episode where the first name is known (or merged), "" if none.
    """

    first_name: str
    first_line_count: int
    second_name: str
    second_line_count: int
    verdict: NameSimilarityVerdict
    direct_reply_count: int
    known_from_episode: str = ""


@dataclass(frozen=True)
class ProjectNameKnowledge:
    """What the other episodes of the project say about character names (empty for a lone script).

    Attributes:
        line_counts: (name, spoken lines in the other episodes, first episode where it speaks).
        merged_names: (variant, kept name, episode title) merges made in the other episodes.
        dismissed_pairs: Pairs of names said to be different characters, anywhere in the project.
        same_character_names: Names of one global character that has several names ("NELI", "Néli").
    """

    line_counts: tuple[tuple[str, int, str], ...] = ()
    merged_names: tuple[tuple[str, str, str], ...] = ()
    dismissed_pairs: tuple[tuple[str, str], ...] = ()
    same_character_names: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True)
class SpeakingTurn:
    """A cue line: who speaks, and whether a direction came since the previous turn."""

    speaker_names: tuple[str, ...]
    follows_direction: bool


@dataclass(frozen=True)
class SharedLineCandidate:
    """A name that looks like several characters speaking together ("Joe + Lala")."""

    name: str
    suggested_parts: tuple[str, ...]


@dataclass(frozen=True)
class GroupLine:
    """A line said by a collective name ("Tous"), waiting for the user to choose its speakers."""

    line_index: int
    scene_title: str
    speaker_name: str
    text: str
    suggested_speakers: tuple[str, ...]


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
    used_keys = {_comparison_key(name) for name in written_names}
    used_keys |= {_comparison_key(part) for _shared_name, parts in decisions.split_names for part in parts}
    used_keys |= {_comparison_key(speaker) for _index, _text, speakers in decisions.line_speakers for speaker in speakers}
    kept_merges: list[tuple[str, str]] = []
    has_new_merge = True
    while has_new_merge:  # a kept merge makes its kept name used: chains are followed
        new_merges = [
            merge for merge in decisions.merged_names if merge not in kept_merges and _comparison_key(merge[0]) in used_keys
        ]
        kept_merges += new_merges
        used_keys |= {_comparison_key(kept_name) for _variant, kept_name in new_merges}
        has_new_merge = bool(new_merges)
    return replace(decisions, merged_names=tuple(merge for merge in decisions.merged_names if merge in kept_merges))


def is_group_name(name: str, decisions: CharacterDecisions) -> bool:
    """True for "Tous", "Tout le monde", "Everyone"… and the names the user marked as groups."""
    name_key = _comparison_key(name)
    return name_key in _BUILT_IN_GROUP_NAME_KEYS or name_key in {_comparison_key(group) for group in decisions.group_names}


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
        if _has_character_segment(classified_line):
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
        if _has_character_segment(classified_line)
        for speaker_name in classified_line.speaker_names
    }
    return replace(
        analyzed_script,
        classified_lines=tuple(resolved_lines),
        character_names=tuple(sorted(character_names, key=str.casefold)),
    )


def find_similar_name_pairs(
    analyzed_script: AnalyzedScript,
    character_stats: list[CharacterStats],
    decisions: CharacterDecisions,
    project_knowledge: ProjectNameKnowledge = ProjectNameKnowledge(),
) -> list[SimilarNamePair]:
    """Pairs of names that look like the same character written differently, known ones and likely typos first.

    The spelling finds the pairs; the conversation decides: two names that reply to each other
    are two characters, a rare name that never replies to the other is probably a typo. With the
    other episodes: their merges are proposed again, their names are compared too, line counts
    are counted over the whole project, and pairs said different anywhere are not proposed.
    """
    candidate_stats = [
        stats
        for stats in character_stats
        if not is_group_name(stats.name, decisions) and not is_shared_name(stats.name)
    ]
    dismissed_pairs = set(decisions.dismissed_similar_pairs)
    dismissed_pairs |= {_sorted_pair(*dismissed_pair) for dismissed_pair in project_knowledge.dismissed_pairs}
    known_pairs = _find_known_elsewhere_pairs(candidate_stats, project_knowledge, dismissed_pairs)
    already_proposed_names = {known_pair.second_name for known_pair in known_pairs}
    project_wide_stats = _count_lines_in_project(candidate_stats, project_knowledge)
    speaking_turns = list_speaking_turns(analyzed_script)
    similar_pairs = []
    for first_index, first_stats in enumerate(project_wide_stats):
        for second_stats in project_wide_stats[first_index + 1 :]:
            if _is_pair_to_propose(first_stats.name, second_stats.name, dismissed_pairs, already_proposed_names):
                similar_pairs.append(build_similar_name_pair(first_stats, second_stats, speaking_turns))
    similar_pairs += _find_pairs_with_other_episodes(project_wide_stats, project_knowledge, dismissed_pairs, already_proposed_names)
    return sort_similar_name_pairs(known_pairs + keep_best_typo_targets(similar_pairs))


def build_similar_name_pair(
    first_stats: CharacterStats, second_stats: CharacterStats, speaking_turns: list[SpeakingTurn]
) -> SimilarNamePair:
    """The most frequent name first (alphabetical on a tie), then the rarer one (the possible typo), with the verdict."""
    frequent_stats, rare_stats = sorted(
        (first_stats, second_stats), key=lambda stats: (-stats.spoken_line_count, stats.name)
    )
    direct_reply_count = _count_direct_replies(speaking_turns, frequent_stats.name, rare_stats.name)
    return SimilarNamePair(
        first_name=frequent_stats.name,
        first_line_count=frequent_stats.spoken_line_count,
        second_name=rare_stats.name,
        second_line_count=rare_stats.spoken_line_count,
        verdict=_decide_verdict(direct_reply_count, rare_stats.spoken_line_count),
        direct_reply_count=direct_reply_count,
    )


def sort_similar_name_pairs(similar_pairs: list[SimilarNamePair]) -> list[SimilarNamePair]:
    """Known pairs first, then likely typos, unsure pairs, and probable different characters."""
    return sorted(similar_pairs, key=lambda pair: _VERDICT_DISPLAY_ORDER.index(pair.verdict))


def is_shared_name(name: str) -> bool:
    """True for a name made of several names ("Joe + Lala")."""
    return bool(_SHARED_NAME_SEPARATOR_PATTERN.search(name))


def are_names_similar(first_name: str, second_name: str) -> bool:
    """Close spelling, or one name starting the other; numbered names ("Type 1"/"Type 2") differ."""
    first_key, second_key = _comparison_key(first_name), _comparison_key(second_name)
    is_only_number_different = _DIGITS_PATTERN.sub("#", first_key) == _DIGITS_PATTERN.sub("#", second_key)
    if is_only_number_different:
        return False
    shorter_key, longer_key = sorted((first_key, second_key), key=len)
    if len(shorter_key) >= _MIN_PREFIX_LENGTH and longer_key.startswith(shorter_key):
        return True
    return _measure_spelling_similarity(first_name, second_name) >= _MIN_SIMILARITY_RATIO


def list_speaking_turns(analyzed_script: AnalyzedScript) -> list[SpeakingTurn]:
    """The cue lines in order, each noting whether a direction (or sound, music, scene) came before it."""
    speaking_turns = []
    has_direction_since_last_turn = False
    for classified_line in analyzed_script.classified_lines:
        if _has_character_segment(classified_line) and classified_line.speaker_names:
            speaking_turns.append(SpeakingTurn(classified_line.speaker_names, has_direction_since_last_turn))
            has_direction_since_last_turn = False
        elif any(segment.element_type in _TURN_SEPARATING_TYPES for segment in classified_line.segments):
            has_direction_since_last_turn = True
    return speaking_turns


def keep_best_typo_targets(similar_pairs: list[SimilarNamePair]) -> list[SimilarNamePair]:
    """A typo close to several names ("Coqulicod": Coquelicod, Coquelicot) is proposed once, with its best target.

    Best target: closest spelling, then the most frequent name. The other pairs of that typo are hidden.
    """
    best_typo_pairs: dict[str, SimilarNamePair] = {}
    for similar_pair in similar_pairs:
        if similar_pair.verdict != NameSimilarityVerdict.TYPO:
            continue
        current_best_pair = best_typo_pairs.get(similar_pair.second_name)
        if current_best_pair is None or _rank_typo_target(similar_pair) > _rank_typo_target(current_best_pair):
            best_typo_pairs[similar_pair.second_name] = similar_pair
    return [
        similar_pair
        for similar_pair in similar_pairs
        if similar_pair.second_name not in best_typo_pairs or similar_pair is best_typo_pairs[similar_pair.second_name]
    ]


def find_shared_line_candidates(
    character_names: tuple[str, ...], decisions: CharacterDecisions, other_episode_names: tuple[str, ...] = ()
) -> list[SharedLineCandidate]:
    """Names made of several names ("Curling + Lala"), with their parts in known spellings (this episode's first)."""
    known_names_by_key = {_comparison_key(name): name for name in other_episode_names}
    known_names_by_key.update({_comparison_key(name): name for name in character_names})
    dismissed_names = set(decisions.dismissed_shared_names)
    candidates = []
    for name in character_names:
        if name in dismissed_names or is_group_name(name, decisions):
            continue
        part_names = [part.strip() for part in _SHARED_NAME_SEPARATOR_PATTERN.split(name) if part.strip()]
        if len(part_names) >= 2:
            suggested_parts = tuple(known_names_by_key.get(_comparison_key(part), part) for part in part_names)
            candidates.append(SharedLineCandidate(name, suggested_parts))
    return candidates


def find_group_lines(analyzed_script: AnalyzedScript, decisions: CharacterDecisions) -> list[GroupLine]:
    """Cue lines of collective names without chosen speakers, with suggested speakers."""
    scenes = list_scenes(analyzed_script)
    decided_line_indexes = {line_index for line_index, _line_text, _speakers in decisions.line_speakers}
    group_lines = []
    for classified_line in analyzed_script.classified_lines:
        is_undecided_group_cue = (
            _has_character_segment(classified_line)
            and is_group_name(classified_line.speaker_name, decisions)
            and classified_line.line_index not in decided_line_indexes
        )
        if not is_undecided_group_cue:
            continue
        scene = find_scene_at(scenes, classified_line.line_index)
        group_lines.append(
            GroupLine(
                line_index=classified_line.line_index,
                scene_title=scene.title if scene else "",
                speaker_name=classified_line.speaker_name,
                text=_collect_dialog_text(analyzed_script, classified_line.line_index),
                suggested_speakers=_suggest_group_speakers(analyzed_script, classified_line.line_index, scenes, decisions),
            )
        )
    return group_lines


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
                _sorted_pair(str(first), str(second)) for first, second in json_decisions.get("dismissed_similar_pairs", [])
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


def _comparison_key(name: str) -> str:
    """Name without accents, case or extra spaces: "Élève  1" -> "eleve 1"."""
    decomposed_name = unicodedata.normalize("NFKD", name)
    name_without_accents = "".join(character for character in decomposed_name if not unicodedata.combining(character))
    return " ".join(name_without_accents.casefold().split())


def _measure_spelling_similarity(first_name: str, second_name: str) -> float:
    """From 0 (nothing in common) to 1 (same name, ignoring case and accents)."""
    return SequenceMatcher(None, _comparison_key(first_name), _comparison_key(second_name)).ratio()


def _count_direct_replies(speaking_turns: list[SpeakingTurn], first_name: str, second_name: str) -> int:
    """How many times one name speaks directly after the other (a direction in between does not count)."""
    direct_reply_count = 0
    for previous_turn, turn in zip(speaking_turns, speaking_turns[1:]):
        if turn.follows_direction:
            continue
        is_first_then_second = first_name in previous_turn.speaker_names and second_name in turn.speaker_names
        is_second_then_first = second_name in previous_turn.speaker_names and first_name in turn.speaker_names
        if is_first_then_second or is_second_then_first:
            direct_reply_count += 1
    return direct_reply_count


def _decide_verdict(direct_reply_count: int, rare_line_count: int) -> NameSimilarityVerdict:
    """A character doesn't answer themselves; a name written once or twice is usually a slip."""
    if direct_reply_count >= 1:
        return NameSimilarityVerdict.TWO_CHARACTERS
    if rare_line_count <= _MAX_LINES_OF_PROBABLE_TYPO:
        return NameSimilarityVerdict.TYPO
    return NameSimilarityVerdict.UNSURE


def _rank_typo_target(similar_pair: SimilarNamePair) -> tuple[float, int]:
    return _measure_spelling_similarity(similar_pair.first_name, similar_pair.second_name), similar_pair.first_line_count


def _find_known_elsewhere_pairs(
    candidate_stats: list[CharacterStats], project_knowledge: ProjectNameKnowledge, dismissed_pairs: set[tuple[str, str]]
) -> list[SimilarNamePair]:
    """Names merged in another episode, or one global character with several names here: propose them again."""
    stats_by_key = {_comparison_key(stats.name): stats for stats in candidate_stats}
    known_pairs = []
    for variant_name, kept_name, episode_title in project_knowledge.merged_names:
        variant_stats = stats_by_key.get(_comparison_key(variant_name))
        kept_stats = stats_by_key.get(_comparison_key(kept_name))
        if variant_stats is None or variant_stats is kept_stats:
            continue
        kept_name_here = kept_stats.name if kept_stats is not None else kept_name
        kept_line_count = kept_stats.spoken_line_count if kept_stats is not None else 0
        known_pairs.append(_build_known_pair(kept_name_here, kept_line_count, variant_stats, episode_title))
    for character_names in project_knowledge.same_character_names:
        names_here = [stats_by_key[_comparison_key(name)] for name in character_names if _comparison_key(name) in stats_by_key]
        names_here = sorted({stats.name: stats for stats in names_here}.values(), key=lambda stats: -stats.spoken_line_count)
        for variant_stats in names_here[1:]:
            known_pairs.append(_build_known_pair(names_here[0].name, names_here[0].spoken_line_count, variant_stats, ""))
    return [
        known_pair
        for known_pair in {known_pair.second_name: known_pair for known_pair in known_pairs}.values()
        if _sorted_pair(known_pair.first_name, known_pair.second_name) not in dismissed_pairs
    ]


def _build_known_pair(kept_name: str, kept_line_count: int, variant_stats: CharacterStats, episode_title: str) -> SimilarNamePair:
    return SimilarNamePair(
        first_name=kept_name,
        first_line_count=kept_line_count,
        second_name=variant_stats.name,
        second_line_count=variant_stats.spoken_line_count,
        verdict=NameSimilarityVerdict.KNOWN_ELSEWHERE,
        direct_reply_count=0,
        known_from_episode=episode_title,
    )


def _count_lines_in_project(
    candidate_stats: list[CharacterStats], project_knowledge: ProjectNameKnowledge
) -> list[CharacterStats]:
    """The same stats, with the lines of the same name in the other episodes added (a verdict for the saga)."""
    other_line_counts: dict[str, int] = {}
    for name, line_count, _episode_title in project_knowledge.line_counts:
        other_line_counts[_comparison_key(name)] = other_line_counts.get(_comparison_key(name), 0) + line_count
    return [
        replace(stats, spoken_line_count=stats.spoken_line_count + other_line_counts.get(_comparison_key(stats.name), 0))
        for stats in candidate_stats
    ]


def _find_pairs_with_other_episodes(
    project_wide_stats: list[CharacterStats],
    project_knowledge: ProjectNameKnowledge,
    dismissed_pairs: set[tuple[str, str]],
    already_proposed_names: set[str],
) -> list[SimilarNamePair]:
    """A name of this episode close to a name that only speaks in other episodes (no replies across episodes)."""
    episode_keys = {_comparison_key(stats.name) for stats in project_wide_stats}
    similar_pairs = []
    for outside_name, outside_line_count, episode_title in project_knowledge.line_counts:
        if _comparison_key(outside_name) in episode_keys or is_shared_name(outside_name):
            continue
        outside_stats = CharacterStats(outside_name, outside_line_count, 0, "")
        for episode_stats in project_wide_stats:
            if _is_pair_to_propose(outside_name, episode_stats.name, dismissed_pairs, already_proposed_names):
                similar_pair = build_similar_name_pair(outside_stats, episode_stats, [])
                similar_pairs.append(replace(similar_pair, known_from_episode=episode_title))
    return similar_pairs


def _is_pair_to_propose(
    first_name: str, second_name: str, dismissed_pairs: set[tuple[str, str]], already_proposed_names: set[str]
) -> bool:
    """Similar names, not said different, and not already proposed as a known pair."""
    if first_name in already_proposed_names or second_name in already_proposed_names:
        return False
    return _sorted_pair(first_name, second_name) not in dismissed_pairs and are_names_similar(first_name, second_name)


def _follow_merges(name: str, kept_names_by_variant: dict[str, str]) -> str:
    """Kept name of a merged variant (merges can chain; cycles are cut)."""
    for _step in range(_MAX_MERGE_CHAIN_LENGTH):
        if name not in kept_names_by_variant:
            break
        name = kept_names_by_variant[name]
    return name


def _sorted_pair(first_name: str, second_name: str) -> tuple[str, str]:
    return tuple(sorted((first_name, second_name)))


def _has_character_segment(classified_line: ClassifiedLine) -> bool:
    return any(segment.element_type == ScriptElementType.CHARACTER for segment in classified_line.segments)


def _without_stale_line_speakers(decisions: CharacterDecisions, lines: tuple[ScriptLine, ...]) -> CharacterDecisions:
    """Drop group line choices whose line text changed since (the script file was edited)."""
    valid_choices = tuple(
        choice for choice in decisions.line_speakers if 0 <= choice[0] < len(lines) and lines[choice[0]].text == choice[1]
    )
    return replace(decisions, line_speakers=valid_choices)


def _collect_dialog_text(analyzed_script: AnalyzedScript, cue_line_index: int) -> str:
    """Dialog of a cue: on the cue line (inline style) and the lines below it (block style)."""
    script_lines = analyzed_script.loaded_script.lines
    cue_speaker_name = analyzed_script.classified_lines[cue_line_index].speaker_name
    dialog_parts = []
    for classified_line in analyzed_script.classified_lines[cue_line_index:]:
        is_next_cue = classified_line.line_index != cue_line_index and _has_character_segment(classified_line)
        if is_next_cue or (classified_line.speaker_name != cue_speaker_name and dialog_parts):
            break
        line_text = script_lines[classified_line.line_index].text
        dialog_parts += [
            line_text[segment.start : segment.end]
            for segment in classified_line.segments
            if segment.element_type == ScriptElementType.DIALOG
        ]
    return " ".join(dialog_parts)


def _suggest_group_speakers(
    analyzed_script: AnalyzedScript, line_index: int, scenes: list, decisions: CharacterDecisions
) -> tuple[str, ...]:
    """Characters (not groups) speaking in the same scene, or near the line without scenes."""
    scene = find_scene_at(scenes, line_index)
    if scene is not None:
        first_index, end_index = scene.line_index, scene.end_line_index
    else:
        first_index, end_index = line_index - _GROUP_LINE_NEIGHBORHOOD, line_index + _GROUP_LINE_NEIGHBORHOOD
    nearby_speakers = {
        speaker_name
        for classified_line in analyzed_script.classified_lines[max(first_index, 0) : end_index]
        for speaker_name in classified_line.speaker_names
        if not is_group_name(speaker_name, decisions)
    }
    return tuple(sorted(nearby_speakers, key=str.casefold))
