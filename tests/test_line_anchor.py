"""Saved decisions find their script line again, one way for every kind of decision."""

from easy_saga.core.episode.script.character_identity import CharacterDecisions, reanchor_line_speakers
from easy_saga.core.episode.script.line_anchor import find_anchored_index, is_line_unchanged, match_unchanged_lines
from easy_saga.core.episode.script.script_line import ScriptLine


def _lines(*texts):
    return tuple(ScriptLine(text) for text in texts)


def test_a_saved_line_is_unchanged_only_with_its_text_at_its_index():
    lines = _lines("NELI", "Par ici !")
    assert is_line_unchanged(lines, 1, "Par ici !")
    assert not is_line_unchanged(lines, 1, "Par là !") and not is_line_unchanged(lines, 5, "Par ici !")


def test_a_moved_line_is_found_at_the_nearest_index_with_its_text():
    texts = {2: "Hello", 10: "Par ici !", 30: "Par ici !"}
    assert find_anchored_index(10, "Par ici !", texts) == 10
    assert find_anchored_index(13, "Par ici !", texts) == 10  # lines added above
    assert find_anchored_index(13, "Gone", texts) is None


def test_unchanged_lines_are_followed_after_a_line_inserted_above():
    old_lines = _lines("SCÈNE 1", "JOE ET NELI", "Bonjour !")
    new_lines = _lines("SCÈNE 1", "[Bruitage de porte]", "JOE ET NELI", "Bonjour !")
    assert match_unchanged_lines(old_lines, new_lines) == {0: 0, 1: 2, 2: 3}


def test_a_group_lines_speakers_follow_a_line_inserted_above():
    """It used to be dropped: the group line's choice was lost as soon as a line was typed above it."""
    old_lines = _lines("SCÈNE 1", "JOE ET NELI", "Bonjour !")
    new_lines = _lines("SCÈNE 1", "[Bruitage de porte]", "JOE ET NELI", "Bonjour !")
    decisions = CharacterDecisions(line_speakers=((1, "JOE ET NELI", ("JOE", "NELI")),))

    followed = reanchor_line_speakers(decisions, old_lines, new_lines)

    assert followed.line_speakers == ((2, "JOE ET NELI", ("JOE", "NELI")),)
