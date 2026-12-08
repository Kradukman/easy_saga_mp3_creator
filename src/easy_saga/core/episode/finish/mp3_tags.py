"""The tags of an MP3 file (ID3), read and written with mutagen.

Saved as ID3 version 2.3: what the most players read (Windows' Explorer, car radios, phones); mutagen turns the 2.4
frames into theirs (the year, the people). A tag left empty is removed from the file; the file's other tags (another
tool's) are kept. The actors are written twice: as the musicians' credits (TMCL, the standard frame) and in a
TXXX:ACTORS text, which more tools show.
"""

from pathlib import Path

from mutagen.id3 import (
    APIC,
    COMM,
    ID3,
    TALB,
    TCON,
    TDRC,
    TIT2,
    TMCL,
    TPE1,
    TPE2,
    TRCK,
    TXXX,
    ID3NoHeaderError,
    PictureType,
)

from easy_saga.core.episode.finish.episode_tags import EpisodeTags

MP3_SUFFIX = ".mp3"
_ID3_VERSION = 3
_UTF16_ENCODING = 1  # the text encoding ID3 2.3 has for any language (UTF-8 came with 2.4)
_ACTORS_DESCRIPTION = "ACTORS"
_ACTOR_ROLE = "Actor"
_ACTORS_SEPARATOR = "; "
_COMMENT_LANGUAGE = "XXX"  # "not said"
_PICTURE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
# The frames this module writes: removed first, so a tag emptied by the user leaves the file.
_WRITTEN_FRAME_KEYS = ("TIT2", "TPE1", "TPE2", "TALB", "TRCK", "TDRC", "TYER", "TCON", "TMCL", "IPLS", "APIC", "COMM")


class UnsupportedTagFormatError(Exception):
    """The file is not an MP3: its tags are not written here."""


def is_taggable(audio_path: Path) -> bool:
    """True for an MP3 file (the only format whose tags are written)."""
    return audio_path.suffix.lower() == MP3_SUFFIX


def write_mp3_tags(audio_path: Path, tags: EpisodeTags) -> None:
    """Write `tags` into the MP3 file (only its tags change, never its sound).

    Raises:
        UnsupportedTagFormatError: not an MP3 file.
        OSError: the file or the cover cannot be read or written.
    """
    if not is_taggable(audio_path):
        raise UnsupportedTagFormatError(audio_path.suffix)
    id3_tags = _read_id3(audio_path)
    for frame_key in _WRITTEN_FRAME_KEYS:
        id3_tags.delall(frame_key)
    id3_tags.delall(f"TXXX:{_ACTORS_DESCRIPTION}")
    for frame in _build_text_frames(tags) + _build_other_frames(tags):
        id3_tags.add(frame)
    id3_tags.save(audio_path, v2_version=_ID3_VERSION)


def read_mp3_tags(audio_path: Path) -> EpisodeTags:
    """The tags of an MP3 file that this module writes (empty ones for a file without tags; the cover is not read
    back: it is not a file of its own)."""
    id3_tags = _read_id3(audio_path)
    track_number, track_total = _parse_track(_read_text(id3_tags, "TRCK"))
    actors_text = _read_text(id3_tags, f"TXXX:{_ACTORS_DESCRIPTION}")
    comments = id3_tags.getall("COMM")
    return EpisodeTags(
        title=_read_text(id3_tags, "TIT2"),
        artist=_read_text(id3_tags, "TPE1"),
        album=_read_text(id3_tags, "TALB"),
        track_number=track_number,
        track_total=track_total,
        year=_read_text(id3_tags, "TDRC"),
        genre=_read_text(id3_tags, "TCON"),
        actors=tuple(actors_text.split(_ACTORS_SEPARATOR)) if actors_text else (),
        comment=str(comments[0].text[0]) if comments and comments[0].text else "",
    )


def _read_id3(audio_path: Path) -> ID3:
    try:
        return ID3(audio_path)
    except ID3NoHeaderError:  # an MP3 without tags yet
        return ID3()


def _build_text_frames(tags: EpisodeTags) -> list:
    track = f"{tags.track_number}/{tags.track_total}" if tags.track_total else str(tags.track_number or "")
    texts = [
        (TIT2, tags.title),
        (TPE1, tags.artist),
        (TPE2, tags.artist),  # the album's artist: players group the episodes under the author with it
        (TALB, tags.album),
        (TRCK, track),
        (TDRC, tags.year),
        (TCON, tags.genre),
    ]
    return [frame_class(encoding=_UTF16_ENCODING, text=[text]) for frame_class, text in texts if text]


def _build_other_frames(tags: EpisodeTags) -> list:
    frames: list = []
    if tags.actors:
        frames.append(TMCL(encoding=_UTF16_ENCODING, people=[[_ACTOR_ROLE, actor] for actor in tags.actors]))
        actors_text = _ACTORS_SEPARATOR.join(tags.actors)
        frames.append(TXXX(encoding=_UTF16_ENCODING, desc=_ACTORS_DESCRIPTION, text=[actors_text]))
    if tags.comment:
        frames.append(COMM(encoding=_UTF16_ENCODING, lang=_COMMENT_LANGUAGE, desc="", text=[tags.comment]))
    if tags.cover_path:
        cover_path = Path(tags.cover_path)
        mime_type = _PICTURE_TYPES.get(cover_path.suffix.lower(), "image/jpeg")
        frames.append(
            APIC(
                encoding=_UTF16_ENCODING,
                mime=mime_type,
                type=PictureType.COVER_FRONT,
                desc="",
                data=cover_path.read_bytes(),
            )
        )
    return frames


def _read_text(id3_tags: ID3, frame_key: str) -> str:
    frame = id3_tags.get(frame_key)
    return str(frame.text[0]) if frame is not None and frame.text else ""


def _parse_track(track_text: str) -> tuple[int | None, int | None]:
    """ "6/8" → (6, 8); "6" → (6, None); "" → (None, None)."""
    number_text, _separator, total_text = track_text.partition("/")
    number = int(number_text) if number_text.strip().isdigit() else None
    total = int(total_text) if total_text.strip().isdigit() else None
    return number, total
