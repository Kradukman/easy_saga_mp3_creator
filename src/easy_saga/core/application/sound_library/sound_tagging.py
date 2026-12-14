"""A sound's final tags: what both models heard checked against its name (`sound_tag_fusion.py`), then the user's
corrections, its own and those of the sounds that sound alike (`tag_corrections.py`). The list, the Reaper database
and the tag editing all ask here, so they always agree.
"""

from collections.abc import Iterable
from pathlib import Path

from easy_saga.core.application.sound_library.library_scan import LibraryFolder, LibrarySound
from easy_saga.core.application.sound_library.sound_tag_fusion import FusionSettings, NameEvidence, choose_tags
from easy_saga.core.application.sound_library.tag_corrections import (
    CorrectionExamples,
    TagCorrection,
    apply_corrections,
)


class SoundTagging:
    """The tag settings and the corrected sounds of the library, as they are now."""

    def __init__(self, fusion_settings: FusionSettings, correction_examples: CorrectionExamples) -> None:
        self.fusion_settings = fusion_settings
        self._correction_examples = correction_examples

    def get_tags(self, sound: LibrarySound) -> list[str]:
        """The sound's tags ([] when it is neither analysed nor corrected)."""
        return apply_corrections(self.get_tags_before_own_correction(sound), sound.correction, [])

    def get_tags_before_own_correction(self, sound: LibrarySound) -> list[str]:
        """The tags the models, the name and the close sounds' corrections give: what the user's own correction
        changes."""
        analysis = sound.analysis
        if analysis is None:
            return []
        name_evidence = NameEvidence(analysis.name_words, analysis.name_label_scores)
        tags = choose_tags(analysis.tagger_scores, analysis.clap_scores, self.fusion_settings, name_evidence)
        close_examples = self._correction_examples.find_close(sound.path, analysis.clap_vector)
        return apply_corrections(tags, None, close_examples)


def build_library_tagging(library_folders: Iterable[LibraryFolder], fusion_settings: FusionSettings) -> SoundTagging:
    """What gives each sound of these folders its tags now: the settings, and the corrected sounds others learn from."""
    corrected_sounds = [
        (sound.path, sound.analysis.clap_vector, sound.correction)
        for library_folder in library_folders
        for sound in library_folder.list_all_audio_files()
        if sound.correction is not None and sound.analysis is not None
    ]
    return SoundTagging(fusion_settings, CorrectionExamples(corrected_sounds))


def make_correction(tags_before: list[str], wanted_tags: list[str]) -> TagCorrection | None:
    """The correction turning `tags_before` into `wanted_tags` (None when they are the same, ignoring case)."""
    before_keys = {tag.casefold() for tag in tags_before}
    wanted_keys = {tag.casefold() for tag in wanted_tags}
    correction = TagCorrection(
        added=tuple(tag for tag in wanted_tags if tag.casefold() not in before_keys),
        removed=tuple(tag for tag in tags_before if tag.casefold() not in wanted_keys),
    )
    return None if correction.is_empty() else correction


def build_corrections(
    sounds: list[LibrarySound], tagging: SoundTagging, removed_tags: list[str], added_tags: list[str]
) -> dict[Path, TagCorrection | None]:
    """Each sound's new correction: its tags without the removed ones, with the added ones, against what the models,
    the name and the close sounds give it."""
    removed_keys = {tag.casefold() for tag in removed_tags}
    corrections = {}
    for sound in sounds:
        wanted_tags = [tag for tag in tagging.get_tags(sound) if tag.casefold() not in removed_keys] + added_tags
        corrections[sound.path] = make_correction(tagging.get_tags_before_own_correction(sound), wanted_tags)
    return corrections
