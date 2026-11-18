"""Tests for the AI second opinion on directions, with fake models (fast, no download)."""

import math
from pathlib import Path

from easy_saga.core.episode.script.analysis.ai_type_refinement import (
    AI_RERANKING_RULE_NAME,
    AI_SIMILARITY_RULE_NAME,
    DIRECTION_TYPE_EXAMPLES,
    TypeExample,
    build_user_type_examples,
    find_directions_to_refine,
    refine_direction_types,
)
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection

SOUND_LINE = "(Des voix crient au loin)"
AMBIGUOUS_LINE = "(Le vieux poste grésille)"
KEYWORD_SOUND_LINE = "(Bruit de porte)"
SAMPLE_SCRIPT_TEXT = "\n".join(
    [
        "NELI -- Par ici! Il y a une navette prete a partir!",
        SOUND_LINE,
        "KERGAN -- (essoufflé) Putain mais tout est bouche!",
        AMBIGUOUS_LINE,
        "NELI -- Ok! Une nouvelle passerelle!",
        KEYWORD_SOUND_LINE,
        "KERGAN -- Super, Go! Go!",
        "NELI -- Partez en premier!",
    ]
)
_TYPE_DIRECTIONS = {
    Type.SOUND_DESIGN: (1.0, 0.0, 0.0),
    Type.MUSIC: (0.0, 1.0, 0.0),
    Type.INDICATION: (0.0, 0.0, 1.0),
}
_EXAMPLE_TYPES = {example.text: example.element_type for example in DIRECTION_TYPE_EXAMPLES}


class FakeTextEmbedder:
    """Built-in examples point to their type; test texts to the vectors given."""

    def __init__(self, vectors_by_text: dict[str, tuple[float, ...]]) -> None:
        self._vectors_by_text = vectors_by_text
        self.embedded_texts: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.embedded_texts.extend(texts)
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        if text in self._vectors_by_text:
            vector = self._vectors_by_text[text]
        elif text in _EXAMPLE_TYPES:
            vector = _TYPE_DIRECTIONS[_EXAMPLE_TYPES[text]]
        else:
            vector = _TYPE_DIRECTIONS[Type.INDICATION]
        vector_norm = math.sqrt(sum(value * value for value in vector))
        return [value / vector_norm for value in vector]


class FakeLabelReranker:
    """Gives each label its probability (whatever the order) and remembers the labels asked."""

    def __init__(self, probabilities_by_label: dict[str, float]) -> None:
        self._probabilities_by_label = probabilities_by_label
        self.asked_labels: list[list[str]] = []

    def rank_labels(self, question: str, labels: list[str]) -> list[float]:
        self.asked_labels.append(labels)
        return [self._probabilities_by_label[label] for label in labels]


def _analyze_sample(tmp_path: Path):
    script_path = tmp_path / "embarquement.txt"
    script_path.write_text(SAMPLE_SCRIPT_TEXT, encoding="utf-8")
    return analyze_script(script_path)


def _line_type(analyzed_script, line_text: str) -> tuple[Type, str, bool]:
    line_index = [line.text for line in analyzed_script.loaded_script.lines].index(line_text)
    segment = analyzed_script.classified_lines[line_index].segments[0]
    return segment.element_type, segment.rule_name, segment.is_doubtful


def test_only_keyword_less_direction_lines_are_reviewed(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    reviewed_texts = [direction.text for direction in find_directions_to_refine(analyzed_script)]
    # "(Bruit de porte)" has a keyword; "(essoufflé)" is inside dialog.
    assert reviewed_texts == ["Des voix crient au loin", "Le vieux poste grésille"]


def test_clear_similarity_changes_the_type_without_the_llm(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    fake_embedder = FakeTextEmbedder({"Des voix crient au loin": _TYPE_DIRECTIONS[Type.SOUND_DESIGN]})
    fake_reranker = FakeLabelReranker({"sound": 0.9, "indication": 0.1})
    refined_script = refine_direction_types(analyzed_script, fake_embedder, fake_reranker)
    assert _line_type(refined_script, SOUND_LINE) == (Type.SOUND_DESIGN, AI_SIMILARITY_RULE_NAME, False)
    assert fake_reranker.asked_labels == []


def test_close_call_asks_the_llm_in_both_orders(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    # Slightly closer to sound than to indication (the rules' type): a close call.
    fake_embedder = FakeTextEmbedder({"Le vieux poste grésille": (1.0, 0.0, 0.995)})
    fake_reranker = FakeLabelReranker({"sound": 0.9, "indication": 0.1})
    refined_script = refine_direction_types(analyzed_script, fake_embedder, fake_reranker)
    assert fake_reranker.asked_labels == [["indication", "sound"], ["sound", "indication"]]
    assert _line_type(refined_script, AMBIGUOUS_LINE) == (Type.SOUND_DESIGN, AI_RERANKING_RULE_NAME, False)


def test_unsure_llm_keeps_the_rules_type_to_check(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    fake_embedder = FakeTextEmbedder({"Le vieux poste grésille": (1.0, 0.0, 0.995)})
    fake_reranker = FakeLabelReranker({"sound": 0.6, "indication": 0.4})
    refined_script = refine_direction_types(analyzed_script, fake_embedder, fake_reranker)
    assert _line_type(refined_script, AMBIGUOUS_LINE) == (Type.INDICATION, AI_RERANKING_RULE_NAME, True)


def test_without_llm_a_close_call_keeps_the_rules_type_to_check(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    fake_embedder = FakeTextEmbedder({"Le vieux poste grésille": (1.0, 0.0, 0.995)})
    refined_script = refine_direction_types(analyzed_script, fake_embedder, None)
    assert _line_type(refined_script, AMBIGUOUS_LINE) == (Type.INDICATION, AI_SIMILARITY_RULE_NAME, True)


def test_agreeing_ai_keeps_the_rule_segment(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    # Default fake vector = indication, and these long lines were not doubtful: nothing changes.
    refined_script = refine_direction_types(analyzed_script, FakeTextEmbedder({}), None)
    assert _line_type(refined_script, SOUND_LINE) == _line_type(analyzed_script, SOUND_LINE)


def test_clear_confirmation_removes_the_doubt_of_a_short_direction(tmp_path):
    script_path = tmp_path / "court.txt"
    script_path.write_text(SAMPLE_SCRIPT_TEXT.replace(SOUND_LINE, "(Il hésite)"), encoding="utf-8")
    analyzed_script = analyze_script(script_path)
    assert _line_type(analyzed_script, "(Il hésite)")[2] is True  # short direction: doubtful for the rules
    refined_script = refine_direction_types(analyzed_script, FakeTextEmbedder({}), None)
    assert _line_type(refined_script, "(Il hésite)") == (Type.INDICATION, AI_SIMILARITY_RULE_NAME, False)


def test_keyword_lines_are_never_changed(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    fake_embedder = FakeTextEmbedder({"Bruit de porte": _TYPE_DIRECTIONS[Type.MUSIC]})
    refined_script = refine_direction_types(analyzed_script, fake_embedder, None)
    assert _line_type(refined_script, KEYWORD_SOUND_LINE) == _line_type(analyzed_script, KEYWORD_SOUND_LINE)
    assert "Bruit de porte" not in fake_embedder.embedded_texts


def test_user_corrections_become_examples(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    line_index = [line.text for line in analyzed_script.loaded_script.lines].index(AMBIGUOUS_LINE)
    user_correction = TypeCorrection(line_index, 0, len(AMBIGUOUS_LINE), Type.MUSIC, AMBIGUOUS_LINE)
    user_examples = build_user_type_examples([user_correction])
    assert user_examples == (TypeExample("Le vieux poste grésille", Type.MUSIC),)
    # A line close to the user's music example becomes music.
    fake_embedder = FakeTextEmbedder({"Le vieux poste grésille": (0.0, 1.0, 0.0)})
    refined_script = refine_direction_types(analyzed_script, fake_embedder, None, user_examples)
    assert _line_type(refined_script, AMBIGUOUS_LINE)[0] == Type.MUSIC


def test_progress_and_cancel(tmp_path):
    analyzed_script = _analyze_sample(tmp_path)
    progress_reports = []
    refine_direction_types(
        analyzed_script,
        FakeTextEmbedder({}),
        None,
        on_progress=lambda done, total: progress_reports.append((done, total)),
    )
    assert progress_reports == [(1, 2), (2, 2)]
    fake_embedder = FakeTextEmbedder({"Des voix crient au loin": _TYPE_DIRECTIONS[Type.SOUND_DESIGN]})
    cancelled_script = refine_direction_types(analyzed_script, fake_embedder, None, is_cancelled=lambda: True)
    assert _line_type(cancelled_script, SOUND_LINE) == _line_type(analyzed_script, SOUND_LINE)
