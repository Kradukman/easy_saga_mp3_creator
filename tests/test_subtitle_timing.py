"""The subtitles as the SRT shows them: kinds left out, long texts cut, two lines at most, shown long enough."""

from dataclasses import replace

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.final_subtitles import SubtitleRow, SubtitleStatus
from easy_saga.core.episode.finish.finish_script_items import SubtitleKind
from easy_saga.core.episode.finish.subtitle_timing import build_srt_segments, wrap_subtitle_text

_EVERY_KIND = frozenset(SubtitleKind)


def _rules():
    return get_configuration().finish.timing


def _row(start: float, end: float, text: str, speaker: str = "", kind=SubtitleKind.DIALOG, status=None) -> SubtitleRow:
    return SubtitleRow(start, end, kind, status or SubtitleStatus.MATCHED, speaker, text)


def test_cut_dialogs_and_kinds_not_shown_stay_out():
    rows = [
        _row(0.0, 2.0, "Bonjour.", "Rémi"),
        _row(3.0, 3.0, "(Cri de victoire)", "Ossatueur", SubtitleKind.CHARACTER_SOUND),
        _row(6.0, 6.0, "(explosion sourde)", kind=SubtitleKind.SOUND_DESIGN),
        _row(9.0, 9.0, "Au revoir.", "Rémi", status=SubtitleStatus.REMOVED),
    ]

    shown = build_srt_segments(rows, frozenset({SubtitleKind.DIALOG, SubtitleKind.CHARACTER_SOUND}), _rules())

    assert [segment.text for segment in shown] == ["Rémi: Bonjour.", "Ossatueur: (Cri de victoire)"]
    assert shown[1].end_seconds - shown[1].start_seconds == _rules().sound_display_seconds


def test_a_long_speech_is_cut_with_the_speaker_on_each_subtitle():
    text = (
        "Il m'a été enlevé par un malandrin encapuchonné. C'était à l'instant, je ne sais plus quoi faire. "
        "Que vais-je devenir sans mon doux Munster, mon chat adoré ?"
    )

    shown = build_srt_segments([_row(10.0, 22.0, text, "Vieille dame")], _EVERY_KIND, _rules())

    assert len(shown) > 1
    assert all(segment.text.startswith("Vieille dame: ") for segment in shown)
    assert shown[0].text.replace("\n", " ").endswith("encapuchonné.")  # cut at a sentence end
    for segment in shown:
        assert len(segment.text.split("\n")) <= 2
        assert all(len(line) <= _rules().largest_line_characters for line in segment.text.split("\n"))
    assert shown[0].start_seconds == 10.0


def test_a_short_subtitle_shows_long_enough_to_be_read_but_ends_before_the_next():
    rows = [_row(0.0, 0.3, "Oui.", "Rémi"), _row(0.5, 2.0, "Non.", "Joris"), _row(5.0, 5.2, "Hein ?", "Rémi")]

    shown = build_srt_segments(rows, _EVERY_KIND, _rules())

    assert shown[0].end_seconds == 0.5 - _rules().smallest_gap_seconds  # stretched up to the next one only
    assert shown[2].end_seconds - shown[2].start_seconds == _rules().smallest_display_seconds


def test_wrapping_cuts_near_the_middle():
    wrapped = wrap_subtitle_text("Rémi: Me voilà madame, je cours, je vole, j'arrive tout de suite !", _rules())

    first_line, second_line = wrapped.split("\n")
    assert abs(len(first_line) - len(second_line)) < 12
    assert wrap_subtitle_text("Rémi: Bonjour.", _rules()) == "Rémi: Bonjour."


_QUICK_ROWS = [
    _row(61.42, 61.52, "Hein ? Que…", "Joris"),
    _row(61.52, 61.52, "(Bruit de sable qui bouge)", kind=SubtitleKind.SOUND_DESIGN),
    _row(62.02, 62.02, "(Petits cris de petit animal)", "Osselait", SubtitleKind.CHARACTER_SOUND),
    _row(62.52, 62.52, "(Réaction protective très violente)", "Ossatueur", SubtitleKind.CHARACTER_SOUND),
]


def test_quick_lines_are_shown_together_one_per_line_with_a_dash():
    shown = build_srt_segments(_QUICK_ROWS, _EVERY_KIND, _rules(), is_grouped=True)

    assert (
        shown[0].text == "- Joris: Hein ? Que…\n- (Bruit de sable qui bouge)\n- Osselait: (Petits cris de petit animal)"
    )
    assert shown[0].start_seconds == 61.42
    assert shown[1].text.replace("\n", " ") == "Ossatueur: (Réaction protective très violente)"  # at most 3 lines


def test_without_grouping_or_when_lines_can_be_read_alone_nothing_is_grouped():
    assert len(build_srt_segments(_QUICK_ROWS, _EVERY_KIND, _rules())) == 4
    slow_rows = [_row(0.0, 2.0, "Bonjour.", "Rémi"), _row(3.0, 5.0, "Salut.", "Joris")]
    assert len(build_srt_segments(slow_rows, _EVERY_KIND, _rules(), is_grouped=True)) == 2


def test_a_long_line_or_a_far_line_stays_alone():
    long_text = "Ce duo de choc remporte donc le Pokémon World Tournament pour la cinquième année !"
    rows = [_row(0.0, 0.2, "Oh !", "Joris"), _row(0.3, 3.0, long_text, "Annonceur")]
    assert build_srt_segments(rows, _EVERY_KIND, _rules(), is_grouped=True)[0].text == "Joris: Oh !"

    far_rules = replace(_rules(), group_largest_seconds=0.5)
    assert len(build_srt_segments(_QUICK_ROWS, _EVERY_KIND, far_rules, is_grouped=True)) == 3


def test_a_sound_found_without_its_length_never_shows_over_the_next_subtitle():
    rows = [
        _row(10.0, 10.0, "(Cri de victoire)", "Ossatueur", SubtitleKind.CHARACTER_SOUND),
        _row(11.0, 13.0, "Bravo !"),
    ]

    sound, dialog = build_srt_segments(rows, _EVERY_KIND, _rules())

    assert sound.end_seconds == 11.0 - _rules().smallest_gap_seconds
    assert dialog.start_seconds == 11.0
