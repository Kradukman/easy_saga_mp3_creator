"""Fixtures of test_character_identity.py, shared with the test files its tests moved to (not tests)."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.character_identity import (
    CharacterDecisions,
    apply_character_decisions,
)
from easy_saga.core.episode.script.script_overview import CharacterStats, compute_character_stats

SAMPLE_SCRIPT_TEXT = "\n".join(
    [
        "SEQUENCE 01",
        "Joe - Bonjour.",
        "Lala - Salut Joe.",
        "Joe - On y va ?",
        "Lala - Allez.",
        "Joe + Lala - Oh no, not that !",
        "Tous - Hourra !",
        "Dupond - Je suis là.",
        "",
        "SEQUENCE 02",
        "Dupont - Bonjour.",
        "Dupont - Encore moi.",
        "Dupont - Toujours moi.",
        "Momo - Coucou.",
        "Tous - Au revoir !",
    ]
)


def _analyze_sample(tmp_path: Path, decisions: CharacterDecisions = CharacterDecisions()):
    script_path = tmp_path / "sample.txt"
    script_path.write_text(SAMPLE_SCRIPT_TEXT, encoding="utf-8")
    return apply_character_decisions(analyze_script(script_path), decisions)


def _stats_by_name(analyzed_script) -> dict[str, CharacterStats]:
    return {stats.name: stats for stats in compute_character_stats(analyzed_script)}
