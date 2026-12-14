# Accessibility statement

Easy Saga MP3 Creator aims to be usable with a screen reader, with the keyboard alone, with low vision and with
color blindness.

## Standard and status

- Standard: **EN 301 549 v3.2.1** (2021-03), the European accessibility standard for software. For an app like this
  one, it means WCAG 2.1 levels A and AA.
- Status: **partially conforms**. The limits are listed below.
- How it was checked: by the developers, with automated tests. There has been no external audit.

## What works

**Seeing the app**
- The **Accessible** theme (Settings ▸ General ▸ Theme, or View ▸ Theme), in light and dark. Text has a contrast of
  at least 4.5:1, and borders, focus and marks at least 3:1. Text is 1.25 times larger, and the focus outline is
  3 pixels wide.
- When your system asks for more contrast (macOS: Increase contrast; Windows: a contrast theme), the app picks the
  Accessible theme by itself, unless you chose a theme in Settings.
- Color is never the only sign: completeness marks also carry ✗ ! ✓, and line types and take kinds also show their
  name.
- Text sizes follow the theme and your system's text size.

**Screen readers** (VoiceOver on macOS, NVDA or Narrator on Windows)
- Every control has a name: buttons, fields, lists, tables, color squares and icon buttons.
- Waveforms say the file's name, where the playhead is, the selection, the clip, the passages whose volume changed
  and the saturated passages. They also announce the result of each key.
- Results that appear without the focus moving are written in a visible text the screen reader can reach.

**Keyboard**
- Every action has a menu item, a button reached with Tab, or a shortcut. You can change the shortcuts in
  Settings ▸ Shortcuts.
- **Shift+F10** (or the Menu key on Windows) opens the right-click menu of the control that has the focus.
- Everything you can drag can also be done from the keyboard:
  - **Alt+Up / Alt+Down** move a plugin in a chain, or an episode in the project tree;
  - an area's title bar menu has Open in its own window, Put it back here and Move to ▸;
  - every file drop has a matching Add or Open action.
- Space plays or pauses. Left and Right jump back and forward; set how far in Settings ▸ General.
- On a focused waveform:

  | Key | Action |
  |---|---|
  | Shift+Left / Shift+Right | select a passage |
  | Up / Down | volume +1 / −1 dB (of the clip, else the selection, else the whole file) |
  | [ / ] | move the clip's start / end to the playhead |
  | Home / End | go to the start / end |
  | + / − / 0 | zoom in, zoom out, whole file |
  | Esc | no selection |

**Voice**
- Livetyping writes the script from your voice, for those who type with difficulty. In the Script tab's editor,
  click 🎤 Livetyping or press **Ctrl+Shift+D** (Cmd+Shift+D on macOS). Say "type" and a line type, then its words:
  "type Character Joe. type Dialog Hello guys", or a character's name and "says": "Joe says hello". Words said without
  a cue continue the current line. Your words are written while you speak, then corrected at each pause.
- To dictate only the words of a dialog or an indication, put the cursor in that line and press **Ctrl+D** (Cmd+D on
  macOS), or choose Dictate this line in its right-click menu. Press it again to stop; leaving the line stops too.
- The state (Listening…, Dictating the line…, Writing…, the words corrected) is written beside the 🎤 Livetyping
  button. Dictation uses the speech model of Tools ▸ Rush analysis….
- Settings ▸ Dictate sets the words that start each line type, in English and in French (typed, or said with Record
  an English cue or Record a French cue), the language you speak and how often a long sentence is written.

**Subtitles**
- Finish ▸ SRT Analysis writes subtitles of the episode for deaf and hard-of-hearing listeners, with each speaker's
  name and the script's indications.

## Known limits

- No one has gone through the whole app with VoiceOver or NVDA yet: some screens may read in an odd order.
- Screen readers report a waveform as a generic area, not as a slider; its state is given in its description.
- Only the Accessible theme is claimed to meet the contrast rules. The other themes keep their own look.
- Reaper, which the app sends its projects to, has its own accessibility. It is outside this app.

## Report a problem

If something in the app can't be used with your setup, please open an issue at
<https://github.com/Kradukman/easy_saga_mp3_creator/issues>. Say what you tried, with which screen reader or
setting, and what happened.

*Statement written on 12 December 2026, updated on 13 December 2026.*
