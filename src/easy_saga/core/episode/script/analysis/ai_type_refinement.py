"""Second opinion of local AI models on the directions the keyword rules could not decide.

Cascade, each step slower than the previous one, so only the hard lines reach the LLM:
1. rules (`direction_classification.py`): a keyword decides ("bruit", "musique"…), never revisited here;
2. similarity: the direction is compared with typed examples (built-in ones plus the
   user's own type corrections); the rules' type is kept or confirmed, and changed only
   when another type clearly wins;
3. re-ranking: on a close call, a small LLM chooses between the rules' type and the other
   one, reading the closest examples and the lines before and after.
The AI is conservative: when it is not clearly sure, the rules' type stays and the line
is left "to check", because a wrong change is worse than no change.

The models are passed in (any object with `embed` / `rank_labels`), so this module
needs no AI package and is tested with fake models.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from easy_saga.core.episode.script.classified_script import AnalyzedScript, ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection
from easy_saga.core.episode.script.line_types import is_direction_type

AI_SIMILARITY_RULE_NAME = "ai_similarity"
AI_RERANKING_RULE_NAME = "ai_reranking"
AI_RULE_NAMES = (AI_SIMILARITY_RULE_NAME, AI_RERANKING_RULE_NAME)

# Similarity margins (e5 similarities are close to each other: 0.80-0.90). Tuned on
# hand-labeled directions of real scripts: above 0.01 the similarity was nearly always right.
# The rules' type is confirmed when it beats every other type by this margin…
MIN_CONFIRMING_SIMILARITY_MARGIN = 0.01
# …and replaced, without asking the LLM, when another type beats it by this margin.
MIN_CHANGING_SIMILARITY_MARGIN = 0.01
# LLM probability needed to change the rules' type (or, the other way, to confirm it).
MIN_RERANKING_CONFIDENCE = 0.85
# Score of a type = mean similarity of its closest examples.
_CLOSEST_EXAMPLES_PER_TYPE = 3
_MAX_CONTEXT_CHARACTERS = 200
_CONTEXT_SEARCH_DISTANCE = 3
_ENCLOSING_CHARACTERS = "()[]{} \t"
# Types that make a line spoken, not a direction line (inline "(hurlant)" are acting indications).
_SPOKEN_TYPES = (ScriptElementType.CHARACTER, ScriptElementType.DIALOG)

# Answer word of each type in the LLM question, and what it means.
_RERANKING_LABELS = {
    ScriptElementType.SOUND_DESIGN: "sound",
    ScriptElementType.MUSIC: "music",
    ScriptElementType.INDICATION: "indication",
}
_RERANKING_LABEL_DESCRIPTIONS = {
    ScriptElementType.SOUND_DESIGN: "a sound effect or an ambience the listener hears "
    "(noises, voices or people far away, crowd, weather, doors, footsteps, explosions)",
    ScriptElementType.MUSIC: "music, a song, a jingle or a theme",
    ScriptElementType.INDICATION: "an acting or stage indication for the actors "
    "(movement, emotion, tone of voice, who does what)",
}


class TextEmbedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        """One normalized vector per text."""


class LabelReranker(Protocol):
    def rank_labels(self, question: str, labels: list[str]) -> list[float]:
        """Probability of each label as the answer to the question."""


@dataclass(frozen=True)
class TypeExample:
    """A direction text and its type, used as a reference for the similarity step."""

    text: str
    element_type: ScriptElementType


@dataclass(frozen=True)
class TypeScore:
    """How close a direction is to the examples of one type."""

    score: float
    element_type: ScriptElementType
    closest_example_texts: tuple[str, ...]


@dataclass(frozen=True)
class DirectionToRefine:
    """A direction segment the rules were not sure about, with its surrounding lines."""

    line_index: int
    segment: ClassifiedSegment
    text: str
    previous_line_text: str
    next_line_text: str


def _examples(element_type: ScriptElementType, *texts: str) -> tuple[TypeExample, ...]:
    return tuple(TypeExample(text, element_type) for text in texts)


DIRECTION_TYPE_EXAMPLES = (
    *_examples(
        ScriptElementType.SOUND_DESIGN,
        "Des gens crient au loin",
        "Une porte claque",
        "Explosions en fond, fuites partout",
        "Pluie battante sur les vitres",
        "Des pas dans le couloir",
        "Le vent souffle dans les arbres",
        "Une sirène de police s'approche",
        "Brouhaha d'une foule",
        "Le téléphone sonne",
        "Coup de tonnerre",
        "Grincement de la porte qui s'ouvre",
        "Moteur de voiture qui démarre",
        "People shouting in the distance",
        "A door slams",
        "Footsteps approaching",
        "Porte",
        "Téléphone",
        "Explosion",
        "Crash métallique",
        "Klaxon",
        "Applaudissements de la foule",
        "Ambiance de marché animé",
        "Glouglou de l'eau",
    ),
    *_examples(
        ScriptElementType.MUSIC,
        "Une mélodie douce au piano",
        "Le thème principal reprend",
        "Air de violon mélancolique",
        "Une fanfare joue au loin",
        "Chant d'une chorale",
        "Musique d'ambiance angoissante",
        "Générique de fin",
        "La radio diffuse un vieux tube",
        "Roulement de tambours épique",
        "Une guitare accompagne la scène",
        "Soft piano melody",
        "The main theme swells",
    ),
    *_examples(
        ScriptElementType.INDICATION,
        "Il se lève",
        "Elle s'assoit lentement",
        "En chuchotant",
        "Énervé",
        "Il hésite",
        "Elle sourit",
        "Ironique",
        "Il lui tend la main",
        "Ils se regardent en silence",
        "Elle s'éloigne vers la fenêtre",
        "Un temps",
        "Il entre dans la pièce",
        "Whispering",
        "He stands up",
        "She leaves the room",
        # Places, transitions and camera directions are indications too.
        "Dans la cuisine",
        "Devant le château",
        "Intérieur appartement, nuit",
        "Transition",
        "Fin de l'épisode",
        "Retour au présent",
        "Plan sur le visage de Marc",
        "Silence",
        "Raccroche",
        "Ils rient",
        "Rougit",
        # Long action descriptions: what the characters do.
        "Il se lève, ouvre la porte et regarde à gauche et à droite",
        "Le groupe arrive sur la route qui mène au village",
        "Elle lui attrape le bras et l'entraîne dehors",
        "Ils s'installent dans le canapé devant la télé",
    ),
)


def build_user_type_examples(type_corrections: Sequence[TypeCorrection]) -> tuple[TypeExample, ...]:
    """The user's corrections to a direction type, as examples: the app learns from each correction."""
    user_examples = []
    for type_correction in type_corrections:
        corrected_text = type_correction.line_text[type_correction.start : type_correction.end]
        corrected_text = corrected_text.strip(_ENCLOSING_CHARACTERS)
        if is_direction_type(type_correction.element_type) and corrected_text:
            user_examples.append(TypeExample(corrected_text, type_correction.element_type))
    return tuple(user_examples)


def find_directions_to_refine(analyzed_script: AnalyzedScript) -> list[DirectionToRefine]:
    """Directions the rules typed without a keyword (indications) or with conflicting keywords.

    Only direction lines are reviewed: short directions inside dialog ("(hurlant)") are
    acting indications. A direction with a sound or music keyword is never questioned.
    """
    directions_to_refine = []
    for classified_line in analyzed_script.classified_lines:
        if any(segment.element_type in _SPOKEN_TYPES for segment in classified_line.segments):
            continue
        for segment in classified_line.segments:
            if _is_uncertain_direction(segment):
                directions_to_refine.append(_build_direction_to_refine(analyzed_script, classified_line, segment))
    return [direction for direction in directions_to_refine if direction.text]


def refine_direction_types(
    analyzed_script: AnalyzedScript,
    text_embedder: TextEmbedder,
    label_reranker: LabelReranker | None,
    user_examples: Sequence[TypeExample] = (),
    on_progress: Callable[[int, int], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> AnalyzedScript:
    """Return a copy of the script where the AI retyped the uncertain directions.

    Args:
        label_reranker: The LLM step; None to decide on similarity only (then close calls stay doubtful).
        user_examples: The user's corrections (see `build_user_type_examples`).
        on_progress: Called with (reviewed directions, total) after each direction.
        is_cancelled: Checked before each direction; when True the work stops and
            what was already decided is returned.
    """
    directions_to_refine = find_directions_to_refine(analyzed_script)
    if not directions_to_refine:
        return analyzed_script
    all_examples = (*DIRECTION_TYPE_EXAMPLES, *user_examples)
    example_vectors = text_embedder.embed([example.text for example in all_examples])
    direction_vectors = text_embedder.embed([direction.text for direction in directions_to_refine])
    refined_segments: dict[tuple[int, int], ClassifiedSegment] = {}
    for direction_number, direction in enumerate(directions_to_refine, start=1):
        if is_cancelled is not None and is_cancelled():
            break
        type_scores = _score_types(direction_vectors[direction_number - 1], all_examples, example_vectors)
        refined_segment = _choose_direction_type(direction, type_scores, label_reranker)
        refined_segments[(direction.line_index, direction.segment.start)] = refined_segment
        if on_progress is not None:
            on_progress(direction_number, len(directions_to_refine))
    return _replace_refined_segments(analyzed_script, refined_segments)


def count_ai_typed_segments(analyzed_script: AnalyzedScript) -> int:
    """Number of segments whose type (or certainty) was changed by the AI."""
    return sum(
        segment.rule_name in AI_RULE_NAMES
        for classified_line in analyzed_script.classified_lines
        for segment in classified_line.segments
    )


def build_reranking_question(direction: DirectionToRefine, candidate_scores: Sequence[TypeScore]) -> str:
    """The question asked to the LLM: the allowed types with their closest examples, the direction and its context."""
    label_lines = []
    for candidate_score in candidate_scores:
        label_word = _RERANKING_LABELS[candidate_score.element_type]
        label_lines.append(f'- "{label_word}": {_RERANKING_LABEL_DESCRIPTIONS[candidate_score.element_type]}.')
        example_texts = "; ".join(candidate_score.closest_example_texts)
        label_lines.append(f"  Examples of {label_word}: {example_texts}")
    answer_words = " or ".join(_RERANKING_LABELS[candidate_score.element_type] for candidate_score in candidate_scores)
    return "\n".join(
        [
            "In an audio fiction script (a radio play), a direction is a text that is not spoken. It is one of:",
            *label_lines,
            "",
            f"Previous line: {direction.previous_line_text or '-'}",
            f"Direction: {direction.text}",
            f"Next line: {direction.next_line_text or '-'}",
            "",
            f"Answer with one word: {answer_words}.",
        ]
    )


# ----- Helpers -----------------------------------------------------------------


def _is_uncertain_direction(segment: ClassifiedSegment) -> bool:
    """Indications have no keyword by definition; sound or music only when the rule hesitated."""
    if segment.element_type == ScriptElementType.INDICATION:
        return True
    # A place is typed by the user or the rules only: the AI knows sound, music and indications.
    is_refined_type = segment.element_type in {example.element_type for example in DIRECTION_TYPE_EXAMPLES}
    return is_direction_type(segment.element_type) and segment.is_doubtful and is_refined_type


def _build_direction_to_refine(
    analyzed_script: AnalyzedScript, classified_line: ClassifiedLine, segment: ClassifiedSegment
) -> DirectionToRefine:
    script_lines = analyzed_script.loaded_script.lines
    line_text = script_lines[classified_line.line_index].text
    return DirectionToRefine(
        line_index=classified_line.line_index,
        segment=segment,
        text=line_text[segment.start : segment.end].strip(_ENCLOSING_CHARACTERS),
        previous_line_text=_find_context_line(analyzed_script, classified_line.line_index, step=-1),
        next_line_text=_find_context_line(analyzed_script, classified_line.line_index, step=1),
    )


def _find_context_line(analyzed_script: AnalyzedScript, line_index: int, step: int) -> str:
    """The nearest non-blank line before (step -1) or after (step 1), shortened."""
    script_lines = analyzed_script.loaded_script.lines
    for distance in range(1, _CONTEXT_SEARCH_DISTANCE + 1):
        context_index = line_index + step * distance
        if not 0 <= context_index < len(script_lines):
            return ""
        context_text = script_lines[context_index].text.strip()
        if context_text:
            return context_text[:_MAX_CONTEXT_CHARACTERS]
    return ""


def _score_types(
    direction_vector: list[float], all_examples: Sequence[TypeExample], example_vectors: list[list[float]]
) -> list[TypeScore]:
    """Score of each direction type, best first; score = mean similarity of its closest examples."""
    examples_by_type: dict[ScriptElementType, list[tuple[float, str]]] = {}
    for example, example_vector in zip(all_examples, example_vectors):
        similarity = _dot_product(direction_vector, example_vector)
        examples_by_type.setdefault(example.element_type, []).append((similarity, example.text))
    type_scores = []
    for element_type, scored_examples in examples_by_type.items():
        closest_examples = sorted(scored_examples, reverse=True)[:_CLOSEST_EXAMPLES_PER_TYPE]
        mean_similarity = sum(similarity for similarity, _text in closest_examples) / len(closest_examples)
        type_scores.append(TypeScore(mean_similarity, element_type, tuple(text for _score, text in closest_examples)))
    return sorted(type_scores, key=lambda type_score: type_score.score, reverse=True)


def _choose_direction_type(
    direction: DirectionToRefine, type_scores: list[TypeScore], label_reranker: LabelReranker | None
) -> ClassifiedSegment:
    """Keep, confirm or change the rules' type (see the module docstring)."""
    rule_segment = direction.segment
    best_score = type_scores[0]
    rule_type_score = next(
        type_score for type_score in type_scores if type_score.element_type == rule_segment.element_type
    )
    if best_score is rule_type_score:
        is_confirmed = best_score.score - type_scores[1].score >= MIN_CONFIRMING_SIMILARITY_MARGIN
        return replace(
            rule_segment, rule_name=AI_SIMILARITY_RULE_NAME, is_doubtful=rule_segment.is_doubtful and not is_confirmed
        )
    if best_score.score - rule_type_score.score >= MIN_CHANGING_SIMILARITY_MARGIN:
        return replace(
            rule_segment, element_type=best_score.element_type, rule_name=AI_SIMILARITY_RULE_NAME, is_doubtful=False
        )
    if label_reranker is None:
        return replace(rule_segment, rule_name=AI_SIMILARITY_RULE_NAME, is_doubtful=True)
    return _rerank_close_call(direction, rule_type_score, best_score, label_reranker)


def _rerank_close_call(
    direction: DirectionToRefine, rule_type_score: TypeScore, other_type_score: TypeScore, label_reranker: LabelReranker
) -> ClassifiedSegment:
    """The LLM chooses between the rules' type and the other type; unsure means "to check"."""
    other_type_probability = _ask_probability_of_second_type(
        direction, rule_type_score, other_type_score, label_reranker
    )
    rule_type_probability = 1.0 - other_type_probability
    if other_type_probability >= MIN_RERANKING_CONFIDENCE:
        return replace(
            direction.segment,
            element_type=other_type_score.element_type,
            rule_name=AI_RERANKING_RULE_NAME,
            is_doubtful=False,
        )
    is_confirmed = rule_type_probability >= MIN_RERANKING_CONFIDENCE
    return replace(direction.segment, rule_name=AI_RERANKING_RULE_NAME, is_doubtful=not is_confirmed)


def _ask_probability_of_second_type(
    direction: DirectionToRefine,
    first_type_score: TypeScore,
    second_type_score: TypeScore,
    label_reranker: LabelReranker,
) -> float:
    """Probability that the second type is right, asked in both orders.

    Small LLMs favor the answer listed first: averaging both orders cancels that bias.
    """
    second_type_probabilities = []
    for candidate_scores in ([first_type_score, second_type_score], [second_type_score, first_type_score]):
        label_probabilities = label_reranker.rank_labels(
            build_reranking_question(direction, candidate_scores),
            [_RERANKING_LABELS[candidate_score.element_type] for candidate_score in candidate_scores],
        )
        second_type_position = candidate_scores.index(second_type_score)
        second_type_probabilities.append(label_probabilities[second_type_position])
    return sum(second_type_probabilities) / len(second_type_probabilities)


def _replace_refined_segments(
    analyzed_script: AnalyzedScript, refined_segments: dict[tuple[int, int], ClassifiedSegment]
) -> AnalyzedScript:
    """Copy of the script with the segments whose type or doubt changed (others keep their rule)."""
    classified_lines = []
    for classified_line in analyzed_script.classified_lines:
        new_segments = tuple(
            _pick_segment(segment, refined_segments.get((classified_line.line_index, segment.start)))
            for segment in classified_line.segments
        )
        classified_lines.append(replace(classified_line, segments=new_segments))
    return replace(analyzed_script, classified_lines=tuple(classified_lines))


def _pick_segment(rule_segment: ClassifiedSegment, refined_segment: ClassifiedSegment | None) -> ClassifiedSegment:
    """Keep the rule's segment when the AI agrees with it (same type, same certainty)."""
    if refined_segment is None:
        return rule_segment
    is_same_decision = (
        refined_segment.element_type == rule_segment.element_type
        and refined_segment.is_doubtful == rule_segment.is_doubtful
    )
    return rule_segment if is_same_decision else refined_segment


def _dot_product(first_vector: list[float], second_vector: list[float]) -> float:
    """Cosine similarity of two normalized vectors."""
    return sum(first_value * second_value for first_value, second_value in zip(first_vector, second_vector))
