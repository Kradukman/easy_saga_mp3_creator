"""A Reaper project whose folders carry effects, written as Reaper writes them (chunks copied from a project Reaper
saved: ReaEQ with a preset, ReaPitch and ReaComp with their defaults), plus an AU, a JS and a CLAP chunk."""

REAEQ_WITH_PRESET = [
    '<VST "VST: ReaEQ (Cockos)" reaeq.vst.dylib 0 "" 1919247729<56535472656571726561657100000000> ""',
    "cWVlcu5e7f4CAAAAAQAAAAAAAAACAAAAAAAAAAIAAAABAAAAAAAAAAIAAAAAAAAArAAAAAEAAAAAAAAA",
    "IQAAAAQAAAAEAAAAAQAAAAAAAAAAwGJAAAAAAAAA8D8AAAAAAAAAQAACAAAAAQAAAAAAAAAAsHNAUkIzz7kJ4D9/arx0kxjgPwACAAAAAQAAAO0/3XZU46NAILi0kp6X",
    "5j8AAAAAAADwPwADAAAAAQAAACE9Pofyk79At7W4S54h5T/fT42XbhIKQAABAAAAAQAAAAAAAAAAAPA/AAAAAEACAABrAQAAAgAAAA==",
    "AHN0b2NrIC0gTW92ZSB0byB0aGUgQmFjawAAAAAA",
]
REAPITCH_DEFAULT = [
    '<VST "VST: ReaPitch (Cockos)" reapitch.vst.dylib 0 "" 1919250531<56535472657063726561706974636800> ""',
    "Y3Blcu5e7f4CAAAAAQAAAAAAAAACAAAAAAAAAAIAAAABAAAAAAAAAAIAAAAAAAAATAAAAAEAAAAAABAA",
    "AAAAAP////8BAAAALAAAAAIAAAAAAAAAAACAPwAAAAAAAAAAAACAPwAAAD8AAAA/AAAAPwAAAD8AAAA/AAAAPwAAAD8AAIA/AAAAPw==",
    "AAAQAAAA",
]
AU_DELAY = ['<AU "AU: AUDelay (Apple)" "Apple: AUDelay" "" 1635083896<0000000000000000> ""', "YXVmeGRlbHlhcHBs"]
JS_METER = ['<JS analysis/loudness_meter ""', "0 - - - - - - - - - -"]
CLAP_PLUGIN = ['<CLAP "CLAP: Surge XT Effects (Surge Synth Team)" org.surge-xt.fx ""', "c3VyZ2U="]


def _fx_chain(*chunks, preset_names=()):
    lines = ["    <FXCHAIN", "      SHOW 0", "      LASTSEL 0", "      DOCKED 0"]
    for chunk_number, chunk in enumerate(chunks):
        lines += ["      BYPASS 0 0 0", f"      {chunk[0]}", *(f"        {line}" for line in chunk[1:]), "      >"]
        if chunk_number < len(preset_names) and preset_names[chunk_number]:
            lines.append(f'      PRESETNAME "{preset_names[chunk_number]}"')
        lines += ["      FLOATPOS 0 0 0 0", "      FXID {00000000-0000-0000-0000-00000000000" + str(chunk_number) + "}"]
        lines.append("      WAK 0 0")
    return [*lines, "    >"]


def _track(name, isbus, fx_lines=()):
    return ["  <TRACK", f'    NAME "{name}"', f"    ISBUS {isbus}", *fx_lines, "  >"]


PROJECT_TEXT = (
    "\n".join(
        [
            '<REAPER_PROJECT 0.1 "7.0" 0',
            *_track("Characters", "1 1"),
            *_track(
                "Obiwan",
                "1 1",
                _fx_chain(
                    REAEQ_WITH_PRESET,
                    REAPITCH_DEFAULT,
                    AU_DELAY,
                    JS_METER,
                    CLAP_PLUGIN,
                    preset_names=("stock - Move to the Back",),
                ),
            ),
            *_track("Obiwan 1", "0 0"),
            *_track("Phone", "2 -1", _fx_chain(REAPITCH_DEFAULT)),
            *_track("Luke Phone", "2 -1", _fx_chain(REAEQ_WITH_PRESET, preset_names=("stock - Move to the Back",))),
            *_track("Ambiance", "0 0", _fx_chain(JS_METER)),
            ">",
        ]
    )
    + "\n"
)
