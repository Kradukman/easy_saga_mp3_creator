"""Reaper's OSC messages decoded: the playhead (/time), play and stop, in a message or a bundle."""

from easy_saga.core.reaper.reaper_osc import decode_osc_packet
from osc_fixtures import build_osc_bundle, build_osc_message


def test_a_message_gives_its_address_and_values():
    assert decode_osc_packet(build_osc_message("/time", 12.5)) == [("/time", [12.5])]
    assert decode_osc_packet(build_osc_message("/play", 1)) == [("/play", [1])]
    assert decode_osc_packet(build_osc_message("/beat/str", "4.2.00")) == [("/beat/str", ["4.2.00"])]


def test_a_bundle_gives_each_of_its_messages():
    bundle = build_osc_bundle(build_osc_message("/play", 0), build_osc_message("/time", 3.0))

    assert decode_osc_packet(bundle) == [("/play", [0]), ("/time", [3.0])]


def test_a_datagram_that_is_not_osc_gives_nothing():
    assert decode_osc_packet(b"hello") == []
