"""Fixtures of test_sound_cues.py, shared with test_sound_design_tab.py (not tests)."""

SCRIPT_TEXT = "\n".join(
    [
        "[Bruitage de porte]",  # before any scene
        "SEQUENCE 01",
        "NELI -- Par ici !",
        "[Bruitage de klaxon]",  # no ambiance yet in this scene
        "Ambiance taverne",
        "JOE -- Une bière.",
        "(coup de marteau)",
        "[Bruitage de verre cassé]",
        "Ambiance gare",  # a place with no sound after it
        "SEQUENCE 02",
        "NELI -- On y va.",
        "[Bruitage de pas]",  # a new scene: no ambiance again
    ]
)
