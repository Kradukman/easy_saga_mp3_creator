"""OSC messages built as Reaper sends them (address, type tags, big-endian values, 4-byte padding): the app's own
encoder (`core/reaper/reaper_osc.py`), and a bundle of them."""

import struct

from easy_saga.core.reaper.reaper_osc import encode_osc_message

build_osc_message = encode_osc_message


def build_osc_bundle(*messages: bytes) -> bytes:
    return b"#bundle\0" + bytes(8) + b"".join(struct.pack(">i", len(message)) + message for message in messages)
