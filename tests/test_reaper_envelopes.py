"""Automation envelopes as Reaper saves them: square switch points, a bypass, a send's volume, points moved."""

from easy_saga.core.reaper.reaper_envelopes import (
    EFFECT_BYPASSED,
    EFFECT_PLAYS,
    AutomationMode,
    build_switch_points,
    read_envelope_points,
    replace_envelope_points,
    write_bypass_envelope,
    write_points_in_mode,
    write_send_volume_envelope,
)

# A bypass automated by the user from 1' to 2' (a point with Reaper's extra fields).
_USERS_ENVELOPE = [
    '      <PARMENV 2:bypass 0 1 0.5 "Bypass / Lowpass"',
    "        ARM 1",
    "        PT 60 0 1",
    "        PT 120 1 1 0 1",
    "      >",
]


def test_switch_points_play_inside_the_ranges_and_join_ranges_that_touch():
    assert build_switch_points([(10.0, 20.0), (20.0, 25.0), (40.0, 50.0)], EFFECT_PLAYS, EFFECT_BYPASSED) == (
        (0.0, 1.0),
        (10.0, 0.0),
        (25.0, 1.0),
        (40.0, 0.0),
        (50.0, 1.0),
    )
    assert build_switch_points([(0.0, 5.0)], EFFECT_PLAYS, EFFECT_BYPASSED) == ((0.0, 0.0), (5.0, 1.0))
    assert build_switch_points([], EFFECT_PLAYS, EFFECT_BYPASSED) == ((0.0, 1.0),)  # never there: always bypassed


def test_a_containers_bypass_and_a_sends_volume_are_written_as_reaper_saves_them():
    bypass_lines = write_bypass_envelope(0, "Taverne", ((0.0, 0.0), (15.0, 1.0)), "  ", "  ")

    assert bypass_lines[0] == '  <PARMENV 0:bypass 0 1 0.5 "Bypass / Taverne"'
    assert bypass_lines[1].startswith("    EGUID {")
    assert bypass_lines[2:] == [
        "    ACT 1 -1",
        "    VIS 1 1 1",
        "    LANEHEIGHT 0 0",
        "    ARM 1",
        "    DEFSHAPE 1 -1 -1",
        "    PT 0.00000000 0 1",
        "    PT 15.00000000 1 1",
        "  >",
    ]
    volume_lines = write_send_volume_envelope(((0.0, 1.0),), "", "  ")
    assert volume_lines[0] == "<AUXVOLENV" and "  PT 0.00000000 1 1" in volume_lines
    assert not any("VOLTYPE" in line for line in volume_lines)  # amplitudes, not fader positions


def test_moving_an_envelope_replaces_only_its_points():
    envelope_lines = [
        '      <PARMENV 2:bypass 0 1 0.5 "Bypass / Lowpass"',
        "        EGUID {2FBA81E8-DCBB-9447-8778-04A4D254EF4E}",
        "        ARM 1",
        "        PT 0 0 1",
        "        PT 493.98 1 1 0 1",
        "      >",
    ]

    moved = replace_envelope_points(envelope_lines, ((0.0, 0.0), (500.0, 1.0)))

    assert moved == [
        *envelope_lines[:3],
        "        PT 0.00000000 0 1",
        "        PT 500.00000000 1 1",
        "      >",
    ]


def test_a_bypass_without_a_parameter_number_is_written_bare():
    assert write_bypass_envelope("", "ReaEQ", ((0.0, 0.0),), "", "  ")[0] == '<PARMENV :bypass 0 1 0.5 "Bypass / ReaEQ"'


def test_the_points_are_read_without_their_extra_fields():
    assert read_envelope_points(_USERS_ENVELOPE) == [(60.0, 0.0), (120.0, 1.0)]


def test_the_users_points_are_kept_overwritten_or_followed_by_the_new_ones():
    new_points = ((0.0, 1.0), (100.0, 0.0), (150.0, 1.0), (200.0, 0.0))

    kept = write_points_in_mode(_USERS_ENVELOPE, new_points, AutomationMode.KEEP)
    overwritten = write_points_in_mode(_USERS_ENVELOPE, new_points, AutomationMode.OVERWRITE)
    after = write_points_in_mode(_USERS_ENVELOPE, new_points, AutomationMode.AFTER)

    assert kept == _USERS_ENVELOPE
    assert read_envelope_points(overwritten) == list(new_points)
    assert after == [
        *_USERS_ENVELOPE[:4],  # the user's lines as they were
        "        PT 120.00000000 0 1",  # from 2', the value the new points have there
        "        PT 150.00000000 1 1",
        "        PT 200.00000000 0 1",
        "      >",
    ]
