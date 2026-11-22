"""Tests for saving and loading a project folder: nothing is analyzed again, nothing is lost."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from easy_saga.core.project.project_model import (
    Actor,
    ActorContact,
    Project,
    ProjectCharacter,
    RecordingSetup,
    build_empty_episode,
)
from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.project.project_storage import (
    EPISODES_FOLDER_NAME,
    PROJECT_FILE_NAME,
    SOURCES_FOLDER_NAME,
    ProjectFileError,
    build_episode_source,
    load_project,
    save_project,
)
from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_structure import SpeechRelation, StructureDecisions
from easy_saga.core.episode.script.text_format import EpisodeFormatting, TextFormat
from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection
from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT, build_custom_layout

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
    )


def test_a_saved_project_loads_back_equal(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"

    save_project(project_folder, project)
    loaded_project = load_project(project_folder)

    assert loaded_project.unreadable_episode_files == ()
    assert loaded_project.project == project
    first_episode_id = project.episodes[0].episode_id
    assert (project_folder / SOURCES_FOLDER_NAME / f"{first_episode_id}.txt").read_text(encoding="utf-8") == SCRIPT_TEXT


def test_saving_only_changed_episodes_and_removing_deleted_ones(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "saga.esaga"
    save_project(project_folder, project)
    first_episode, second_episode = project.episodes
    first_episode_file = project_folder / EPISODES_FOLDER_NAME / f"{first_episode.episode_id}.json"
    marked_text = first_episode_file.read_text(encoding="utf-8") + "  "  # still valid JSON; gone if written again
    first_episode_file.write_text(marked_text, encoding="utf-8")
    renamed_project = project.with_episode(replace(second_episode, title="Épisode 2 bis"))

    save_project(project_folder, renamed_project, changed_episode_ids={second_episode.episode_id})

    assert first_episode_file.read_text(encoding="utf-8") == marked_text  # unchanged episode: not written again
    assert load_project(project_folder).project == renamed_project
    without_first = renamed_project.without_episode(first_episode.episode_id)
    save_project(project_folder, without_first, changed_episode_ids=set())
    assert sorted(path.stem for path in (project_folder / EPISODES_FOLDER_NAME).iterdir()) == [
        second_episode.episode_id
    ]
    assert load_project(project_folder).project == without_first


def test_a_damaged_episode_is_reported_and_the_others_still_open(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "saga.esaga"
    save_project(project_folder, project)
    damaged_episode_id = project.episodes[0].episode_id
    (project_folder / EPISODES_FOLDER_NAME / f"{damaged_episode_id}.json").write_text("{not json", encoding="utf-8")

    loaded_project = load_project(project_folder)

    assert loaded_project.unreadable_episode_files == (f"{damaged_episode_id}.json",)
    assert [episode.title for episode in loaded_project.project.episodes] == ["Episode 2"]


@pytest.mark.parametrize(
    "project_file_content", ["[1, 2]", "{broken", json.dumps({"format_version": 99, "episodes": []})]
)
def test_a_damaged_or_newer_project_file_is_refused(tmp_path: Path, project_file_content: str):
    project_folder = tmp_path / "saga.esaga"
    project_folder.mkdir()
    (project_folder / PROJECT_FILE_NAME).write_text(project_file_content, encoding="utf-8")

    with pytest.raises(ProjectFileError):
        load_project(project_folder)


def test_a_missing_project_is_refused(tmp_path: Path):
    with pytest.raises(ProjectFileError):
        load_project(tmp_path / "nothing.esaga")


def test_an_episode_saved_with_a_single_rush_or_none_opens(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    first_episode_id = project.episodes[0].episode_id
    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{first_episode_id}.json"
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    del json_episode["rush_paths"]
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")
    assert load_project(project_folder).project.episodes[0].rush_paths == ()

    json_episode["rush_path"] = "/rushes/old.wav"  # saved before several rushes
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")
    assert load_project(project_folder).project.episodes[0].rush_paths == ("/rushes/old.wav",)


def test_transcripts_are_srt_files_in_the_project_and_removed_ones_are_deleted(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    first_episode = project.episodes[0]
    srt_path = project_folder / "transcripts" / f"{first_episode.episode_id}-1.srt"
    assert "Par ici ! Vite !" in srt_path.read_text(encoding="utf-8")

    without_transcripts = replace(first_episode, rush_transcripts=())
    save_project(project_folder, replace(project, episodes=(without_transcripts, project.episodes[1])))

    assert not srt_path.exists()


def test_a_missing_srt_file_only_loses_its_transcript(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    for srt_path in (project_folder / "transcripts").glob("*.srt"):
        srt_path.unlink()

    loaded_project = load_project(project_folder)

    assert loaded_project.unreadable_episode_files == ()
    assert loaded_project.project.episodes[0].rush_transcripts == ()


def test_an_old_transcript_entry_without_clips_loads_with_empty_marks(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{project.episodes[0].episode_id}.json"
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    del json_episode["rush_transcripts"][0]["clips"]
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")

    (transcript,) = load_project(project_folder).project.episodes[0].rush_transcripts

    assert transcript.clip_marks == (ClipMarks(), ClipMarks())
