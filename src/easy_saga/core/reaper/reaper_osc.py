"""Reaper's OSC messages (Open Sound Control), as it sends them to a device set up in Preferences ▸ Control/OSC/web.

A UDP datagram holds a message (an address such as `/time`, its type tags, its values) or a `#bundle` of messages.
Strings are padded with zeros to 4 bytes; floats and ints are 4 bytes, big-endian. Reaper sends `/time` (the playhead
in seconds, about 11 times a second while playing, and once when it moves while stopped) and `/play` / `/stop` (1 or
0), tested with Reaper 7 on macOS.
"""

import struct

OscValue = float | int | str
_BUNDLE_HEADER = b"#bundle\0"
_BUNDLE_TIME_TAG_END = 16  # the header and the bundle's 8-byte time tag
_WORD = 4  # OSC aligns everything on 4 bytes


def decode_osc_packet(data: bytes) -> list[tuple[str, list[OscValue]]]:
    """The messages of a datagram, as (address, values); a datagram that is not OSC gives []."""
    try:
        if data.startswith(_BUNDLE_HEADER):
            return _decode_bundle(data)
        return [_decode_message(data)]
    except (ValueError, struct.error):
        return []


def encode_osc_message(address: str, *values: OscValue) -> bytes:
    """An OSC message as Reaper reads it: the address, the type tags, then each value (a float, an int, a string),
    big-endian, every part padded to 4 bytes (`/time 12.5` moves Reaper's playhead)."""
    type_tags = "," + "".join(
        "f" if isinstance(value, float) else "i" if isinstance(value, int) else "s" for value in values
    )
    arguments = b"".join(
        struct.pack(">f", value)
        if isinstance(value, float)
        else struct.pack(">i", value)
        if isinstance(value, int)
        else _pad_string(value)
        for value in values
    )
    return _pad_string(address) + _pad_string(type_tags) + arguments


def _pad_string(text: str) -> bytes:
    data = text.encode("utf-8") + b"\0"
    return data + b"\0" * (-len(data) % _WORD)


def _decode_bundle(data: bytes) -> list[tuple[str, list[OscValue]]]:
    messages = []
    offset = _BUNDLE_TIME_TAG_END
    while offset + _WORD <= len(data):
        (size,) = struct.unpack(">i", data[offset : offset + _WORD])
        messages.extend(decode_osc_packet(data[offset + _WORD : offset + _WORD + size]))
        offset += _WORD + size
    return messages


def _decode_message(data: bytes) -> tuple[str, list[OscValue]]:
    address, offset = _read_string(data, 0)
    if offset >= len(data):
        return address, []
    type_tags, offset = _read_string(data, offset)
    values: list[OscValue] = []
    for type_tag in type_tags.removeprefix(","):
        if type_tag == "f":
            values.append(struct.unpack(">f", data[offset : offset + _WORD])[0])
            offset += _WORD
        elif type_tag == "i":
            values.append(struct.unpack(">i", data[offset : offset + _WORD])[0])
            offset += _WORD
        elif type_tag == "s":
            text, offset = _read_string(data, offset)
            values.append(text)
    return address, values


def _read_string(data: bytes, offset: int) -> tuple[str, int]:
    """The zero-ended string at `offset`, and the offset after its padding."""
    end = data.index(b"\0", offset)
    padded_end = end + _WORD - (end % _WORD)
    return data[offset:end].decode("utf-8", "replace"), padded_end
