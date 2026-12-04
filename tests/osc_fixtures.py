"""OSC messages built as Reaper sends them (address, type tags, big-endian values, 4-byte padding)."""

import struct


def _padded(text: str) -> bytes:
    data = text.encode("utf-8") + b"\0"
    return data + b"\0" * (-len(data) % 4)


def build_osc_message(address: str, *values: float | int | str) -> bytes:
    type_tags = "," + "".join(
        "f" if isinstance(value, float) else "i" if isinstance(value, int) else "s" for value in values
    )
    arguments = b"".join(
        struct.pack(">f", value)
        if isinstance(value, float)
        else struct.pack(">i", value)
        if isinstance(value, int)
        else _padded(value)
        for value in values
    )
    return _padded(address) + _padded(type_tags) + arguments


def build_osc_bundle(*messages: bytes) -> bytes:
    return b"#bundle\0" + bytes(8) + b"".join(struct.pack(">i", len(message)) + message for message in messages)
