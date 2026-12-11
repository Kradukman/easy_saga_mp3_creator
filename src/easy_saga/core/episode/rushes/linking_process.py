"""The linking of the clips as the linking process runs it: that process has its own memory, so the configuration is
given with each task."""

from easy_saga.core.common.configuration.active import set_configuration
from easy_saga.core.common.configuration.sections import Configuration
from easy_saga.core.episode.rushes.dialog_matching import MatchingSettings, link_clips_to_dialogs
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.rushes.script_dialogs import DialogLine


def link_clips_with(
    configuration: Configuration,
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    actor_ids_by_speaker: dict[str, str],
    matching_settings: MatchingSettings,
) -> tuple[RushTranscript, ...]:
    """Link the clips in another process: the configuration is sent with the work."""
    set_configuration(configuration)
    return link_clips_to_dialogs(transcripts, dialog_lines, actor_ids_by_speaker, matching_settings)
