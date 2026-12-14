"""Tests for format profile detection and line classification on small synthetic scripts."""

from easy_saga.core.episode.script.analysis.character_cue_parsing import CharacterCueStyle
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.analysis.script_format_profile import detect_script_format_profile
from easy_saga.core.episode.script.script_line import ScriptLine
from easy_saga.core.episode.script.analysis.script_line_classifier import classify_script_lines


def _classify(lines: list[ScriptLine]):
    """Detect the profile and classify; return (profile, classified lines, character names)."""
    script_lines = tuple(lines)
    profile = detect_script_format_profile(script_lines)
    classified_lines, character_names = classify_script_lines(script_lines, profile)
    return profile, classified_lines, character_names


def _typed_texts(lines: list[ScriptLine], classified_line) -> list[tuple[Type, str]]:
    """(type, text) of each segment of one classified line."""
    line_text = lines[classified_line.line_index].text
    return [(segment.element_type, line_text[segment.start : segment.end]) for segment in classified_line.segments]


def _block_style_script() -> list[ScriptLine]:
    """Centered names, casting list on top, VO and case variants, directions."""
    lines = [ScriptLine(text="Distribution"), ScriptLine(text="GeeF : Jerefa"), ScriptLine(text="")]
    for speaker, dialog in [
        ("Jerefa VO", "Je m'appelle Jerefa."),
        ("Olrich", "Bon, Jerefa, tu arrêtes."),
        ("Jerefa", "Mais Olrich ! Je remets le son."),
        ("Olrich", "(soupire) Jusqu'à preuve du contraire."),
        ("JEREFA", "Même avec la nouvelle orthographe ?"),
        ("Olrich", "Oui."),
    ]:
        lines += [
            ScriptLine(text=speaker, is_centered=True, is_bold=True),
            ScriptLine(text=dialog),
            ScriptLine(text=""),
        ]
    lines += [ScriptLine(text="Bruitage de train", is_italic=True), ScriptLine(text="[Générique]")]
    return lines


def test_block_style_profile_skips_the_casting_list():
    profile, classified_lines, character_names = _classify(_block_style_script())

    assert profile.cue_style == CharacterCueStyle.CENTERED_NAME_LINE
    assert profile.body_start_line_index == 3
    assert classified_lines[1].segments[0].element_type == Type.FRONT_MATTER
    assert character_names == ("Jerefa", "Olrich")


def test_block_style_segments():
    lines = _block_style_script()
    _profile, classified_lines, _names = _classify(lines)

    assert _typed_texts(lines, classified_lines[3]) == [(Type.CHARACTER, "Jerefa"), (Type.INDICATION, "VO")]
    assert classified_lines[4].speaker_name == "Jerefa"
    # Keywords inside dialog are not sound design.
    assert _typed_texts(lines, classified_lines[10]) == [(Type.DIALOG, "Mais Olrich ! Je remets le son.")]
    assert _typed_texts(lines, classified_lines[13]) == [
        (Type.INDICATION, "(soupire)"),
        (Type.DIALOG, "Jusqu'à preuve du contraire."),
    ]
    assert classified_lines[16].speaker_name == "Jerefa"  # "JEREFA" spelled in upper case
    assert _typed_texts(lines, classified_lines[-2]) == [(Type.SOUND_DESIGN, "Bruitage de train")]
    assert _typed_texts(lines, classified_lines[-1]) == [(Type.MUSIC, "[Générique]")]


def test_inline_style_with_qualifiers():
    lines = [ScriptLine(text="(Panique dans un hangar)")]
    for _ in range(3):
        lines += [
            ScriptLine(text="Juge - (coup de marteau) Silence !"),
            ScriptLine(text="Feuille (Richoult sera caché) - (hurlant) 2 PLUS 2 !"),
        ]
    profile, classified_lines, character_names = _classify(lines)

    assert profile.cue_style == CharacterCueStyle.INLINE and profile.inline_separator == " - "
    assert character_names == ("Feuille", "Juge")
    assert _typed_texts(lines, classified_lines[2]) == [
        (Type.CHARACTER, "Feuille"),
        (Type.INDICATION, "(Richoult sera caché)"),
        (Type.INDICATION, "(hurlant)"),
        (Type.DIALOG, "2 PLUS 2 !"),
    ]
    assert _typed_texts(lines, classified_lines[0]) == [(Type.INDICATION, "(Panique dans un hangar)")]


def test_name_line_with_colon_and_headings():
    lines = [ScriptLine(text="CASTING"), ScriptLine(text="Tyfus : Siridius"), ScriptLine(text="")]
    lines += [ScriptLine(text="SEQUENCE 01"), ScriptLine(text="(Tyfus se réveille)", is_italic=True)]
    for _ in range(3):
        lines += [
            ScriptLine(text="Tyfus : "),
            ScriptLine(text="(baille)", is_italic=True),
            ScriptLine(text="Piouf."),
            ScriptLine(text=""),
        ]
    profile, classified_lines, character_names = _classify(lines)

    assert profile.cue_style == CharacterCueStyle.NAME_LINE_WITH_COLON
    assert profile.body_start_line_index == 3
    assert classified_lines[3].segments[0].element_type == Type.SCENE
    assert character_names == ("Tyfus",)
    assert [classified_lines[index].segments[0].element_type for index in (5, 6, 7)] == [
        Type.CHARACTER,
        Type.INDICATION,
        Type.DIALOG,
    ]


def test_native_fdx_types_are_used():
    lines = [
        ScriptLine(text="DUPONT", source_element_type="Character"),
        ScriptLine(text="(en chuchotant)", source_element_type="Parenthetical"),
        ScriptLine(text="Viens ici.", source_element_type="Dialogue"),
        ScriptLine(text="Une porte grince.", source_element_type="Action"),
    ]
    profile, classified_lines, character_names = _classify(lines)

    assert profile.cue_style == CharacterCueStyle.NATIVE
    assert character_names == ("DUPONT",)
    assert [classified_line.segments[0].element_type for classified_line in classified_lines] == [
        Type.CHARACTER,
        Type.INDICATION,
        Type.DIALOG,
        Type.SOUND_DESIGN,  # an untyped Final Draft action: the glossary hears a door creak
    ]
    assert classified_lines[2].speaker_name == "DUPONT"
    assert classified_lines[3].speaker_name == ""  # an action ends the speech


def test_notes_are_not_play_content():
    lines = [ScriptLine(text="// idée : blague sur le PQ")]
    _profile, classified_lines, _names = _classify(lines)
    assert classified_lines[0].segments[0].element_type == Type.NOTE


def _inline_speeches(*extra_lines: str) -> list[ScriptLine]:
    """Three inline speeches of Trubli and the judge (enough for the convention), then the extra lines."""
    texts = ["Juge - Silence.", "Trubli - Objection !", "Juge - Encore ?", "Trubli - Oui.", "Juge - Bien.", ""]
    return [ScriptLine(text=text) for text in texts + list(extra_lines)]


def test_paragraph_after_an_inline_speech_goes_on_with_it_to_check():
    lines = _inline_speeches("Trubli - Hum… OBJECTION !", "Ceci est inadmissible.", "Petit deux, la voiture.", "")

    _profile, classified_lines, _names = _classify(lines)

    for continuation_line in classified_lines[7:9]:
        assert continuation_line.speaker_names == ("Trubli",)
        assert [(segment.element_type, segment.is_doubtful) for segment in continuation_line.segments] == [
            (Type.DIALOG, True)
        ]


def test_inline_speech_ends_at_a_whole_line_direction_or_a_silence():
    lines = _inline_speeches("Trubli - Hum.", "[pas]", "Juge - Alors ?", "…")

    _profile, classified_lines, _names = _classify(lines)

    assert classified_lines[7].speaker_names == () and classified_lines[7].segments[0].element_type != Type.DIALOG
    assert classified_lines[9].speaker_names == ()


def test_direction_over_several_paragraphs_holds_no_cue():
    lines = _inline_speeches(
        "[On voit la boutique la nuit.",
        "Bandeau titre: Le lendemain matin. Le facteur arrive.",
        "Intérieur appart.]",
        "",
        "Juge - Reprenons.",
    )

    _profile, classified_lines, character_names = _classify(lines)

    for direction_line in classified_lines[6:9]:
        assert [segment.element_type for segment in direction_line.segments] == [Type.INDICATION]
        assert direction_line.speaker_names == ()
    assert "Bandeau titre" not in character_names


def test_a_native_place_paragraph_is_a_place():
    lines = [
        ScriptLine(text="DUPONT", source_element_type="Character"),
        ScriptLine(text="Viens ici.", source_element_type="Dialogue"),
        ScriptLine(text="Taverne bondée", source_element_type="Place"),
    ]
    _profile, classified_lines, _character_names = _classify(lines)
    assert classified_lines[2].segments[0].element_type == Type.PLACE


def test_angle_brackets_mark_directions_like_parentheses():
    lines = [
        ScriptLine(text="KAREN -- Bonjour."),
        ScriptLine(text="SERVEUR -- Salut."),
        ScriptLine(text="KAREN -- Ah <bruit de papier> merci."),
        ScriptLine(text="SERVEUR -- De rien."),
        ScriptLine(text="KAREN -- Au revoir."),
        ScriptLine(text="<explosion sourde>"),
    ]
    _profile, classified_lines, _names = _classify(lines)

    typed_inline = _typed_texts(lines, classified_lines[2])
    assert typed_inline[2:] == [(Type.SOUND_DESIGN, "<bruit de papier>"), (Type.DIALOG, "merci.")]
    assert classified_lines[5].segments[0].element_type == Type.SOUND_DESIGN


def test_curly_brackets_in_a_dialog_mark_a_direction_too():
    lines = [
        ScriptLine(text="KAREN -- Bonjour."),
        ScriptLine(text="SERVEUR -- Salut."),
        ScriptLine(text="KAREN -- Ah {elle rit} merci."),
        ScriptLine(text="SERVEUR -- De rien."),
        ScriptLine(text="KAREN -- Au revoir."),
    ]
    _profile, classified_lines, _names = _classify(lines)

    typed_inline = _typed_texts(lines, classified_lines[2])
    assert [text for _type, text in typed_inline[2:]] == ["{elle rit}", "merci."]
    assert typed_inline[2][0] != Type.DIALOG and typed_inline[3][0] == Type.DIALOG


def _centered(text: str, is_bold: bool = False) -> ScriptLine:
    return ScriptLine(text=text, is_centered=True, is_bold=is_bold)


def _centered_speeches_script() -> list[ScriptLine]:
    """Laid out like Projet 646: everything centered, each name then its speech, a bold heading above the story."""
    lines = [_centered("Rémi sans Amis - Épisode 6"), ScriptLine(text=""), ScriptLine(text="Cyril Plisnier")]
    lines += [ScriptLine(text=""), _centered("Nouveau générique", is_bold=True)]
    lines += [_centered("Voix Off"), _centered("C’est après avoir échappé aux dures lois du travail…")]
    for dialog in ("J’en peux plus…", "J’ai faim.", "On mange ?"):
        lines += [_centered("Rémi"), _centered(dialog), _centered("Vitalis"), _centered("Bientôt.")]
    lines += [_centered("Vieille dame"), _centered("A TAAAABLE"), _centered("Rémi"), _centered("J’arrive !")]
    lines += [_centered("Voix off"), _centered("Que d’aventures !")]
    return lines


def test_a_narrator_s_speech_before_the_hero_s_first_line_is_in_the_body():
    lines = _centered_speeches_script()
    profile, classified_lines, character_names = _classify(lines)

    assert profile.body_start_line_index == 5
    assert _typed_texts(lines, classified_lines[4]) == [(Type.FRONT_MATTER, "Nouveau générique")]
    assert classified_lines[5].speaker_names == ("Voix Off",)
    assert _typed_texts(lines, classified_lines[6])[0][0] == Type.DIALOG
    assert character_names == ("Rémi", "Vieille dame", "Vitalis", "Voix Off")


def test_a_short_speech_right_after_its_speaker_s_name_is_not_a_name():
    lines = _centered_speeches_script()
    _profile, classified_lines, _character_names = _classify(lines)
    speech_index = next(index for index, line in enumerate(lines) if line.text == "A TAAAABLE")

    assert _typed_texts(lines, classified_lines[speech_index]) == [(Type.DIALOG, "A TAAAABLE")]
    assert classified_lines[speech_index].speaker_names == ("Vieille dame",)
    assert classified_lines[speech_index + 1].is_cue_line  # "Rémi", a main character, stays a name


def test_a_title_formatted_like_the_names_keeps_its_credits_out_of_the_body():
    """Bold centered names, dialogs not centered: the centered credits under the title are no speech."""
    lines = [_centered("La loge 4", is_bold=True), _centered("Scénario : Kradukman"), ScriptLine(text="")]
    for speaker, dialog in [("Jill", "Bonjour."), ("Cladall", "Salut."), ("Jill", "Ça va ?"), ("Cladall", "Oui.")]:
        lines += [_centered(speaker, is_bold=True), ScriptLine(text=dialog), ScriptLine(text="")]
    lines += [_centered("Jill", is_bold=True), ScriptLine(text="Au revoir."), ScriptLine(text="")]
    lines += [_centered("Cladall", is_bold=True), ScriptLine(text="Ciao."), _centered("Plan large")]
    profile, _classified_lines, character_names = _classify(lines)

    assert profile.body_start_line_index == 3
    assert character_names == ("Cladall", "Jill")
