"""A small finished-episode script shared by the Finish tests: inline cues, a non-human character, sound design."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.classified_script import AnalyzedScript

SCRIPT_TEXT = """Scène 1 – Le tournoi

(Musique de tournoi)

Annonceur : Et c'est Joris qui remporte ce duel grâce à son fidèle Ossatueur !

Ossatueur : (Cri de victoire)

Joris : Bravo Ossatueur, on a gagné le tournoi !

Annonceur : (au micro) Quelle finale, mesdames et messieurs !

<explosion sourde>

Joris : Qu'est-ce que c'était que ce bruit ?

Annonceur : Restez calmes, tout va bien.

Joris : Ossatueur, reviens ici tout de suite !

Ossatueur : (Grogne de façon menaçante)
"""


def analyze_finish_script(tmp_path: Path, text: str = SCRIPT_TEXT) -> AnalyzedScript:
    script_path = tmp_path / "episode.txt"
    script_path.write_text(text, encoding="utf-8")
    return analyze_script(script_path)
