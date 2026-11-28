"""Kinds of content found in an audio fiction script."""

from enum import Enum


class ScriptElementType(Enum):
    """What a piece of script text is, once classified."""

    SCENE = "scene"  # heading: episode, sequence, scene, chapter
    CHARACTER = "character"  # name of the character who speaks next
    DIALOG = "dialog"  # words to be spoken by the character
    INDICATION = "indication"  # acting or stage direction: (whispering), [the door opens]
    SOUND_DESIGN = "sound_design"  # sound effect or ambience: [Bruitage de porte]
    MUSIC = "music"  # music cue: Générique, Musique de fin
    PLACE = "place"  # a place and its ambience: [Ambiance taverne], [Bar, la nuit]
    NOTE = "note"  # writer's comment, not part of the play: // idea for later
    FRONT_MATTER = "front_matter"  # title, credits, casting before the script body
    OTHER = "other"  # anything not recognized

    @classmethod
    def _missing_(cls, value: object) -> "ScriptElementType | None":
        """Read the values saved before a rename (projects, page layouts): "chapter" is now SCENE."""
        return cls.SCENE if value == "chapter" else None
