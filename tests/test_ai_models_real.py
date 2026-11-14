"""Accuracy of the real AI models on labeled directions (run only where the models are downloaded).

These lines are not built-in examples, so they measure how well the cascade generalizes.
Run again after changing a model, the examples, the question or a threshold.
"""

import time

import pytest

from easy_saga.core.episode.script.analysis.ai_type_refinement import refine_direction_types
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.ml.label_reranker import LabelReranker
from easy_saga.ml.model_files import EMBEDDING_MODEL, LABEL_MODEL, get_model_folder
from easy_saga.ml.text_embedder import TextEmbedder

LABELED_DIRECTIONS = [
    ("Des gens hurlent au loin", Type.SOUND_DESIGN),
    ("Des chiens aboient dans la cour", Type.SOUND_DESIGN),
    ("Le verre se brise sur le sol", Type.SOUND_DESIGN),
    ("Une alarme retentit dans tout le vaisseau", Type.SOUND_DESIGN),
    ("Le feu crépite dans la cheminée", Type.SOUND_DESIGN),
    ("Une voiture freine brusquement", Type.SOUND_DESIGN),
    ("Des coups frappés à la porte", Type.SOUND_DESIGN),
    ("Rires d'enfants dans le jardin", Type.SOUND_DESIGN),
    ("Gunshots outside", Type.SOUND_DESIGN),
    ("Un piano joue doucement dans le salon", Type.MUSIC),
    ("Un air d'accordéon", Type.MUSIC),
    ("Violons dramatiques", Type.MUSIC),
    ("Il s'approche d'elle", Type.INDICATION),
    ("Elle range ses affaires", Type.INDICATION),
    ("Furieux", Type.INDICATION),
    ("Il se gratte la tête", Type.INDICATION),
    ("Elle baisse les yeux", Type.INDICATION),
    ("Ils s'installent à table", Type.INDICATION),
    ("Il ouvre la lettre", Type.INDICATION),
    ("Dans le bureau du commissaire", Type.INDICATION),
    ("Le groupe se dirige vers la sortie", Type.INDICATION),
    ("Avec un accent anglais", Type.INDICATION),
    ("He sits down", Type.INDICATION),
]
MIN_RIGHT_OR_TO_CHECK_RATE = 0.9  # a wrong type is acceptable only when it is left "to check"
MIN_RIGHT_RATE = 0.7
MAX_SECONDS_PER_DIRECTION = 1.0


@pytest.fixture(scope="module")
def real_models(real_ai_models_folder):
    """Load the models once for the module (a few seconds)."""
    return (
        TextEmbedder(get_model_folder(EMBEDDING_MODEL, real_ai_models_folder)),
        LabelReranker(get_model_folder(LABEL_MODEL, real_ai_models_folder)),
    )


def _write_script_with_directions(tmp_path):
    """One direction line between two dialog lines, so the rules see them as directions."""
    script_lines = []
    for direction_text, _expected_type in LABELED_DIRECTIONS:
        script_lines += ["NELI -- On y va.", f"({direction_text})", "KERGAN -- D'accord."]
    script_path = tmp_path / "directions.txt"
    script_path.write_text("\n".join(script_lines), encoding="utf-8")
    return script_path


def test_real_models_type_directions_well(tmp_path, real_models):
    analyzed_script = analyze_script(_write_script_with_directions(tmp_path))
    started_at = time.monotonic()
    refined_script = refine_direction_types(analyzed_script, *real_models)
    elapsed_seconds = time.monotonic() - started_at

    right_count = right_or_to_check_count = 0
    for direction_number, (_direction_text, expected_type) in enumerate(LABELED_DIRECTIONS):
        segment = refined_script.classified_lines[direction_number * 3 + 1].segments[0]
        right_count += segment.element_type == expected_type
        right_or_to_check_count += segment.element_type == expected_type or segment.is_doubtful
    assert right_count / len(LABELED_DIRECTIONS) >= MIN_RIGHT_RATE
    assert right_or_to_check_count / len(LABELED_DIRECTIONS) >= MIN_RIGHT_OR_TO_CHECK_RATE
    assert elapsed_seconds / len(LABELED_DIRECTIONS) <= MAX_SECONDS_PER_DIRECTION

