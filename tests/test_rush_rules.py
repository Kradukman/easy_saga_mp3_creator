"""The rush rules of the configuration files: a changed one changes the results, in the linking process too, never what
the user decided; results saved with other rules are computed again."""

from dataclasses import replace

import numpy
import soundfile

from dialog_matching_fixtures import _dialog_lines, _transcript
from easy_saga.audio.waveform_peaks_cache import get_waveform_peaks
from easy_saga.core.common.configuration.active import get_configuration, set_configuration
from easy_saga.core.episode.rushes.dialog_matching import MatchingSettings, link_clips_to_dialogs, measure_similarity
from easy_saga.core.episode.rushes.linking_signature import compute_linking_signature
from easy_saga.core.episode.rushes.rush_gain import RushGain, get_gain_db_at, with_gain_added
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, TakeKind
from easy_saga.ui.common.background_process import forget_python_process
from easy_saga.ui.episode.rushes.dialog_linking import link_and_mark_clips

ALMOST = "Par ici, vite ! La porte est ouverte."  # of "Par ici, vite ! La porte est fermée."


def _change(table_name: str, **values) -> None:
    rushes = get_configuration().rushes
    table = replace(getattr(rushes, table_name), **values)
    set_configuration(replace(get_configuration(), rushes=replace(rushes, **{table_name: table})))


def test_a_stricter_rule_makes_a_bad_take_of_a_good_one():
    [linked] = link_clips_to_dialogs((_transcript(ALMOST),), _dialog_lines())
    assert linked.clip_marks[0].kind == TakeKind.GOOD
    _change("matching", good_take_similarity=0.99)
    [linked] = link_clips_to_dialogs((_transcript(ALMOST),), _dialog_lines())
    assert linked.clip_marks[0].kind == TakeKind.BAD


def test_the_linking_process_uses_the_rules_of_now():
    """It has its own memory, kept from one linking to the next."""
    try:
        for similarity, kind in ((0.7, TakeKind.GOOD), (0.99, TakeKind.BAD), (0.7, TakeKind.GOOD)):
            _change("matching", good_take_similarity=similarity)
            [linked] = link_and_mark_clips((_transcript(ALMOST),), _dialog_lines(), {}, None, MatchingSettings())
            assert linked.clip_marks[0].kind == kind
    finally:
        forget_python_process()


def test_what_the_user_decided_never_changes():
    dialog_line = _dialog_lines()[1]
    link = ClipLink(dialog_line.line_index, dialog_line.text)
    marks = ClipMarks(link, TakeKind.GOOD, is_link_set_by_user=True, is_kind_set_by_user=True)
    _change("matching", good_take_similarity=1.0, good_take_coverage=1.0, bad_take_precision=1.0)
    [linked] = link_clips_to_dialogs((_transcript(ALMOST, clip_marks=(marks,)),), _dialog_lines())
    assert linked.clip_marks == (marks,)


def test_only_other_rules_change_the_saved_signature():
    def sign():
        return compute_linking_signature((_transcript(ALMOST),), _dialog_lines(), {}, MatchingSettings(), False)

    first_signature = sign()
    _change("volume", highest_gain_db=3.0)  # not read by the linking
    assert sign() == first_signature
    for table_name, values in (
        ("matching", {"nearby_dialogs": 3}),
        ("coverage", {"stray_dialog_coverage": 0.1}),
        ("improvisation", {"long_word_letters": 5}),
    ):
        set_configuration(None)
        _change(table_name, **values)
        assert sign() != first_signature
    set_configuration(None)
    assert sign() == first_signature


def test_the_default_settings_and_the_remembered_scores_follow_the_rules():
    clip_text, dialog_text = "faudrait passer en hyperspace", "faudra passer en hyper espace"
    assert measure_similarity(clip_text, dialog_text) > 0.9
    _change("matching", said_alike_letter_similarity=1.0)
    assert MatchingSettings().said_alike_letter_similarity == 1.0
    assert measure_similarity(clip_text, dialog_text) < 0.9


def test_the_volume_and_saturation_limits_follow_the_rules(tmp_path):
    audio_path, cache_folder = tmp_path / "loud.wav", tmp_path / "cache"
    soundfile.write(str(audio_path), numpy.full(8000, 0.9, dtype="float32"), 16000, subtype="FLOAT")
    assert get_waveform_peaks(audio_path, cache_folder).saturations == ()
    _change("saturation", level=0.5)
    assert len(get_waveform_peaks(audio_path, cache_folder).saturations) == 1  # not the saved ones
    set_configuration(None)
    assert get_waveform_peaks(audio_path, cache_folder).saturations == ()


def test_the_gain_limits_follow_the_rules():
    assert get_gain_db_at(with_gain_added(RushGain(), 0.0, 2.0, 20.0), 1.0) == 20.0
    _change("volume", highest_gain_db=6.0)
    assert get_gain_db_at(with_gain_added(RushGain(), 0.0, 2.0, 20.0), 1.0) == 6.0
