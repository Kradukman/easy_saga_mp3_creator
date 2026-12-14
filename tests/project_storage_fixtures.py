"""Fixtures of test_project_storage.py, shared with the test files its tests moved to (not tests)."""

from dataclasses import replace
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection
from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT, build_custom_layout
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_structure import SpeechRelation, StructureDecisions
from easy_saga.core.episode.script.text_format import EpisodeFormatting, TextFormat
from easy_saga.core.episode.sound_design.sound_recommendations import CueRecommendations, RecommendedSound
from easy_saga.core.project.project_model import (
    Actor,
    ActorContact,
    Project,
    ProjectCharacter,
    RecordingSetup,
    build_empty_episode,
)
from easy_saga.core.project.project_storage import (
    build_episode_source,
)

SCRIPT_TEXT = "\n".join(
    [
        "SEQUENCE 01",
        "NELI -- Par ici ! (hurlant) Vite !",
        "MERE -- Oh non.",
        "NELI -- On y va.",
        "MERE -- Attends.",
        "NELI -- Encore.",
        "MERE -- Oui.",
        "[porte qui claque]",
    ]
)


def _build_project(tmp_path: Path) -> Project:
    """A project with an imported episode (with decisions) and a typed one."""
    script_path = tmp_path / "ep1.txt"
    script_path.write_text(SCRIPT_TEXT, encoding="utf-8")
    analyzed_script = analyze_script(script_path)
    script_lines = analyzed_script.loaded_script.lines
    imported_episode = replace(
        build_empty_episode("Episode 1"),
        rule_based_script=analyzed_script,
        automatic_script=analyzed_script,
        is_text_edited=False,
        source=build_episode_source(script_path),
        type_corrections=(TypeCorrection(7, 0, 18, ScriptElementType.MUSIC, script_lines[7].text),),
        character_decisions=CharacterDecisions().with_merge("MERE", "NELI"),
        structure_decisions=StructureDecisions().with_speech_relation(
            2, script_lines[2].text, SpeechRelation.SIMULTANEOUS
        ),
        page_layout_key="original",
        rush_paths=("/rushes/ep1_take2.wav", "/rushes/ep1_take3.flac"),
        rush_gains=(("/rushes/ep1_take2.wav", RushGain((GainPassage(1.0, 2.5, 6.0),))),),
        sound_recommendations=(
            CueRecommendations(3, script_lines[3].text, (RecommendedSound("/sfx/door.wav", 0.72, to_use=False),)),
        ),
        rush_transcripts=(
            RushTranscript(
                "/rushes/ep1_take2.wav",
                "fr",
                1234,
                5678,
                (SubtitleSegment(1.5, 3.25, "Par ici ! Vite !"), SubtitleSegment(4.0, 5.0, "On la refait ?")),
                (
                    ClipMarks(ClipLink(1, "Par ici ! Vite !"), TakeKind.BAD, is_kind_set_by_user=True, voice=1),
                    ClipMarks(kind=TakeKind.BLOOPER, is_kind_set_by_user=True, voice=2),
                ),
                outtake_voices=frozenset({2}),
                different_voice_pairs=frozenset({(1, 2)}),
            ),
        ),
        formatting=EpisodeFormatting().with_type_format(
            ScriptElementType.SCENE, TextFormat(is_bold=True, text_color="#ff0000")
        ),
    )
    custom_layout = build_custom_layout(US_PODCAST_LAYOUT, (), "Mon format")
    return Project(
        name="Ma saga",
        episodes=(imported_episode, build_empty_episode("Episode 2")),
        characters=(
            ProjectCharacter(
                "ch_1",
                "Neli",
                "Une sorcière",
                ("NELI",),
                recording_setups=(RecordingSetup("su_1", "VO", ("vo", "voix off")),),
                staging_markers=("au telephone",),
                actor_id="ac_1",
                highlight_color="#ff8800",
            ),
        ),
        actors=(Actor("ac_1", "Alice", (ActorContact("Discord", "alice#1234"),), "Free on weekends"),),
        page_layouts=(custom_layout,),
        dismissed_similar_pairs=(("Dupond", "Dupont"),),
        dictionary_words=("glandouille", "Kergaria"),
        reaper_track_kinds=(("bruitages", "sound_design"),),
    )
